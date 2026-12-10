"""The engine in a process of its own, so that it can be stopped at any moment without stopping the run.

A *process* is a running program with its own memory. The engine is run in a
second Python process, started by this one: loaded once, and then asked for
one thing after another over a *pipe*, a channel between the two processes
along which Python objects are sent. Each step forward the engine reports
comes back along the pipe as it happens, and then the answer.

Stopping it is ending its process. Nothing in the engine has to listen for
that, so a stop takes effect at once, wherever the engine is; and when the
process has ended, the operating system takes back everything it held,
memory and video memory alike. The next request starts a new process, in
which the engine is loaded afresh.

`EngineInItsOwnProcess` is itself an engine, behind the same seam: the rest
of the tool does not know the difference. It is given the engine's class (or
any function that makes one) and makes the engine in the new process.

No engine's process is left running:

- `close`, which the tool calls when a run is over however it ended, ends it;
- so does anything that cuts a request short, Ctrl+C included, since the
  engine is then in the middle of something nobody will wait for;
- so does the end of the tool, should it end without `close` (`atexit`);
- and the engine's process ends itself if the tool's process is gone, killed
  from outside for example (`_end_with_the_tool`).

Ctrl+C in a console window reaches every process in it, the engine's too. The
engine's process takes no notice: the tool decides what an interruption ends.
"""

import atexit
import multiprocessing
import multiprocessing.connection
import os
import signal
import sys
import threading
import traceback
from pathlib import Path
from typing import Callable, Sequence

from mdcopy.engine import (
    TO_FREE_MEMORY,
    Engine,
    EngineDescription,
    EngineFailure,
    EngineStopped,
    PageResult,
    Progress,
    ReadingSettings,
)

# How often, at most, the tool looks up from waiting on the engine: so that
# Ctrl+C is noticed at once on Windows too.
_LOOK_UP_EVERY = 0.5  # seconds


class EngineBroke(Exception):
    """The engine broke in a way nobody foresaw. Its message names the error, as `TypeName: message`.

    The engine's own report of the error, with where in its code it happened,
    is attached as the cause (`__cause__`), so that it is in Python's report
    of this one, and so in the run's log.
    """


class _TheEnginesReport(Exception):
    """The engine's own report of an error, as text: what `raise ... from` attaches to `EngineBroke`."""

    def __str__(self) -> str:
        return "\n\n" + self.args[0]


class EngineInItsOwnProcess:
    """An engine run in a process of its own. Nothing is started until it is first asked something.

    `stop` may be called from another thread while a request is under way;
    every other method is called from one thread only.
    """

    def __init__(self, make_engine: Callable[[], Engine]):
        self._make_engine = make_engine
        self._process = None
        self._connection = None
        self._loaded = False  # whether the engine in the running process has been loaded
        self._stop_asked = False  # by the request under way; cleared at the next request
        self._process_stopped = False  # since the process was started; it is ending, if not yet ended
        self._description: EngineDescription | None = None
        self._ends_with_the_tool = False

    def describe(self) -> EngineDescription:
        # What the engine is does not change while the tool runs: asked once.
        if self._description is None:
            self._description = self._ask(_DESCRIBE)
        return self._description

    def load(self, report: Callable[[Progress], None]) -> None:
        self._start_if_not_running()
        if not self._loaded:
            self._ask(_LOAD, report=report)
            self._loaded = True

    def page_count(self, pdf: Path) -> int:
        return self._ask(_PAGE_COUNT, pdf)

    def read_pages(
        self,
        pdf: Path,
        physical_pages: Sequence[int],
        report: Callable[[Progress], None],
        how: ReadingSettings,
    ) -> list[PageResult]:
        return self._ask(_READ_PAGES, pdf, list(physical_pages), how, report=report)

    def stop(self) -> None:
        # Called from the 15-minute rule's own thread. It only ends the
        # process; the thread that waits on the engine sees that at once,
        # raises EngineStopped, and clears up.
        self._stop_asked = True
        self._process_stopped = True
        process = self._process
        if process is not None:
            try:
                process.kill()
            # The main thread may have ended and closed the process in the
            # meantime: then there is nothing left to stop.
            except ValueError:
                pass

    def close(self) -> None:
        self._end_the_process()

    def _start_if_not_running(self) -> None:
        # A process that was stopped may not have ended yet: it is never asked anything more.
        if self._process is not None and self._process.is_alive() and not self._process_stopped:
            return
        self._end_the_process()
        self._process_stopped = False
        # "spawn" starts the new process as a fresh Python, which is the only
        # way there is on Windows, and the same on every system.
        context = multiprocessing.get_context("spawn")
        this_end, its_end = context.Pipe()
        process = context.Process(
            target=_serve, args=(self._make_engine, its_end), name="mdcopy engine"
        )
        process.start()
        # The new process has its own copy of its end of the pipe.
        its_end.close()
        self._process, self._connection = process, this_end
        self._loaded = False
        if not self._ends_with_the_tool:
            atexit.register(self._end_the_process)
            self._ends_with_the_tool = True

    def _end_the_process(self) -> None:
        process, connection = self._process, self._connection
        self._process, self._connection, self._loaded = None, None, False
        if process is not None:
            process.kill()
            process.join()
            process.close()
        if connection is not None:
            connection.close()

    def _ask(self, request: str, *arguments, report: Callable[[Progress], None] | None = None):
        """Send the engine a request and wait for its answer, passing on each step forward to `report`."""
        self._stop_asked = False
        self._start_if_not_running()
        try:
            self._connection.send((request, arguments))
            kind, value = self._wait_for_the_answer(report)
        # Anything that cuts the request short, Ctrl+C included, leaves the
        # engine busy with something nobody will wait for: its process is ended.
        except BaseException:
            self._end_the_process()
            raise
        if kind == _ANSWER:
            return value
        if kind == _FAILURE:
            raise EngineFailure(value)
        name, message, its_report = value
        raise EngineBroke(f"{name}: {message}") from _TheEnginesReport(its_report)

    def _wait_for_the_answer(self, report: Callable[[Progress], None] | None) -> tuple[str, object]:
        connection, process = self._connection, self._process
        while True:
            multiprocessing.connection.wait([connection, process.sentinel], timeout=_LOOK_UP_EVERY)
            if self._stop_asked:
                raise EngineStopped()
            # What the engine sent before its process ended is read first. On
            # Windows, looking into a pipe whose other end has gone, with
            # nothing left in it, raises an error (`OSError`).
            try:
                message = connection.recv() if connection.poll() else None
            except (EOFError, OSError):
                raise self._ended_unexpectedly(process) from None
            if message is None:
                if not process.is_alive():
                    raise self._ended_unexpectedly(process)
                continue
            kind, value = message
            if kind == _STEP:
                report(value)
                continue
            return kind, value

    def _ended_unexpectedly(self, process) -> EngineFailure:
        if self._stop_asked:
            return EngineStopped()
        # Its end of the pipe is gone; the process itself may take a moment
        # more to end, or hang on the way out.
        process.join(timeout=10)
        if process.exitcode is None:
            process.kill()
            process.join()
        return EngineFailure(
            f"The engine's process ended unexpectedly (exit code {process.exitcode}).\n"
            "That can happen when the computer runs out of memory.\n"
            f"{TO_FREE_MEMORY}"
        )


# What the tool asks the engine's process: one of the engine's methods.
_DESCRIBE = "describe"
_LOAD = "load"
_PAGE_COUNT = "page_count"
_READ_PAGES = "read_pages"

# What the engine's process sends back: a step forward; or, at the end, the
# answer, a failure the engine named, or an error nobody foresaw.
_STEP = "step"
_ANSWER = "answer"
_FAILURE = "failure"
_BROKE = "broke"


def _serve(make_engine: Callable[[], Engine], connection) -> None:
    """The whole life of the engine's process: make the engine, then answer one request after another."""
    # Ctrl+C is the tool's to deal with, not the engine's.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    threading.Thread(target=_end_with_the_tool, daemon=True).start()
    # What the engine prints, its progress bars among them, would only
    # muddle what the tool prints in the same window. Python's own output is
    # sent nowhere, and so is what the libraries under it write straight to
    # the window (`dup2` puts "nowhere" in the place of the window's outputs,
    # numbers 1 and 2).
    nowhere = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = sys.stderr = nowhere
    for output in (1, 2):
        try:
            os.dup2(nowhere.fileno(), output)
        except OSError:
            pass

    # The engine may report from more than one thread at a time (while it
    # fetches its model files, for example). The lock lets one in at a time.
    sending = threading.Lock()

    def send(message: tuple) -> None:
        with sending:
            connection.send(message)

    def report(progress: Progress) -> None:
        send((_STEP, progress))

    def broke(error: Exception) -> tuple:
        return (_BROKE, (type(error).__name__, str(error), traceback.format_exc()))

    # An engine that cannot even be made says so at every request.
    try:
        engine, made_wrong = make_engine(), None
    except Exception as error:
        engine, made_wrong = None, broke(error)

    while True:
        try:
            request, arguments = connection.recv()
        except EOFError:
            # The tool has let go of its end of the pipe.
            return
        if made_wrong is not None:
            send(made_wrong)
            continue
        try:
            if request == _DESCRIBE:
                answer = engine.describe()
            elif request == _LOAD:
                answer = engine.load(report)
            elif request == _PAGE_COUNT:
                answer = engine.page_count(*arguments)
            elif request == _READ_PAGES:
                pdf, physical_pages, how = arguments
                answer = engine.read_pages(pdf, physical_pages, report, how)
            else:
                raise ValueError(f"The engine's process was asked {request!r}, which it does not know.")
        except EngineFailure as failure:
            send((_FAILURE, str(failure)))
        except Exception as error:
            send(broke(error))
        else:
            try:
                send((_ANSWER, answer))
            # An answer that cannot be sent along the pipe is sent as an
            # error: nothing of it has gone yet, as it is made ready first.
            except Exception as error:
                send(broke(error))


def _end_with_the_tool() -> None:
    """Wait until the tool's process has ended, then end this one, whatever it is doing."""
    multiprocessing.parent_process().join()
    os._exit(1)
