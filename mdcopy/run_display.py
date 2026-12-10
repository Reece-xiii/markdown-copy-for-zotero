"""What a run shows while a file is converted (spec CH-50).

In a terminal window, one line is rewritten in place:

    File 2 of 5 | page batch 2 of 3, reading the lines of text: 12 of 100 | no step for 1 min 05 s

It is drawn afresh at each step the engine reports, and every second in
between, so that the time without a step keeps counting while the engine is
silent and the user can see that the run is alive. It shows no speed and no
time remaining. When the file is over the line is wiped, and what comes next
("Converted.", "Failed:", "Skipped:") is printed in its place.

Sent anywhere else, to a file or another program, steps are lines of their
own: "  reading pages: 12 of 251". The run's log gets the steps as lines in
both cases. The engine may report a step every second, so a step is a line
only when it begins other work, finishes its work, or comes 20 seconds or
more after the last line; the line in place is drawn at every step.

Nothing here touches the 15-minute rule: the display only reads the clock.

The install script shows the fetching of the engine's model files in the same
way, outside any run (`outside_a_run`): the line in place has no file to
name, and there is no log.
"""

import contextlib
import os
import threading
from typing import Callable, Iterator, Protocol, TextIO

from mdcopy.engine import Progress
from mdcopy.run_log import RunLog
from mdcopy.stalls import Clock, Waking

# A function that is told of each step the engine reports.
Show = Callable[[Progress], None]


class RunDisplay(Protocol):
    def file(self, number: int, in_all: int) -> contextlib.AbstractContextManager[Show]:
        """Used with `with` while file `number` of `in_all` is converted: gives the function to tell each step to."""
        ...


def for_the_run(window: TextIO, stdout_logged: TextIO, log: RunLog, clock: Clock) -> RunDisplay:
    """The display for a run whose output goes to `window`.

    `stdout_logged` is the same output with every line also going into the
    log: the very one the rest of the run prints to, so that a line half
    printed elsewhere and a step never mix in the log.
    """
    if _is_a_terminal_window(window):
        return OneLineInPlace(window, log, clock)
    return StepsAsLines(stdout_logged, clock)


@contextlib.contextmanager
def outside_a_run(window: TextIO, clock: Clock) -> Iterator[Show]:
    """Used with `with` around work that is no file of a run: gives the function to tell each step to.

    In a terminal window the steps are one line rewritten in place, wiped
    when the work is over; anywhere else they are lines, thinned as a run's.
    """
    if not _is_a_terminal_window(window):
        with StepsAsLines(window, clock).file(1, 1) as show:
            yield show
        return
    line = _LiveLine(window, clock, which_file="")
    line.begin()
    try:
        yield line.step
    finally:
        line.end()


def _is_a_terminal_window(window: TextIO) -> bool:
    # `isatty` says whether the output goes to a terminal window; something
    # that is not a file at all may not have it.
    try:
        return window.isatty()
    except (AttributeError, ValueError):
        return False


def step_in_words(progress: Progress) -> str:
    return f"{progress.doing}: {progress.done} of {progress.of}"


# A step is written as a line at most this often, unless it begins other
# work or finishes its work, so that a long batch does not fill a file.
SECONDS_BETWEEN_LINES = 20


class _OneLineEvery20Seconds:
    """Says which of a file's steps are written as lines."""

    def __init__(self, clock: Clock):
        self._clock = clock
        self._doing: str | None = None
        self._at = 0.0

    def wants(self, progress: Progress) -> bool:
        now = self._clock.now()
        finished = progress.done >= progress.of
        if progress.doing != self._doing or finished or now - self._at >= SECONDS_BETWEEN_LINES:
            self._doing, self._at = progress.doing, now
            return True
        return False


class StepsAsLines:
    """Steps on lines of their own, into the log as well, as `stdout_logged` does."""

    def __init__(self, stdout_logged: TextIO, clock: Clock):
        self._stdout_logged = stdout_logged
        self._clock = clock

    @contextlib.contextmanager
    def file(self, number: int, in_all: int) -> Iterator[Show]:
        lines = _OneLineEvery20Seconds(self._clock)

        def show(progress: Progress) -> None:
            if lines.wants(progress):
                # flush=True makes the line appear at once: it is there to
                # show that the run is alive.
                print(f"  {step_in_words(progress)}", file=self._stdout_logged, flush=True)

        yield show


class OneLineInPlace:
    """One line in a terminal window, rewritten in place; the steps go into the log as lines."""

    def __init__(self, window: TextIO, log: RunLog, clock: Clock):
        self._window = window
        self._log = log
        self._clock = clock

    @contextlib.contextmanager
    def file(self, number: int, in_all: int) -> Iterator[Show]:
        line = _LiveLine(self._window, self._clock, f"File {number} of {in_all}")
        lines_in_the_log = _OneLineEvery20Seconds(self._clock)
        line.begin()
        try:

            def show(progress: Progress) -> None:
                if lines_in_the_log.wants(progress):
                    self._log.write(f"  {step_in_words(progress)}")
                line.step(progress)

            yield show
        # However the file ends, Ctrl+C included, the line is wiped and stops
        # counting, so that what is printed next stands on a clean line.
        finally:
            line.end()


# A terminal window's width, in characters, when it cannot be found out.
WIDTH_IF_UNKNOWN = 80


class _LiveLine:
    """The line in place for one file, and the counting that redraws it every second.

    `which_file` is empty for work that is no file of a run.
    """

    def __init__(self, window: TextIO, clock: Clock, which_file: str):
        self._window = window
        self._clock = clock
        self._which_file = which_file
        self._doing = "starting"
        self._last_step = clock.now()
        self._drawn = 0  # how many characters the line holds now
        self._waking: Waking | None = None
        self._over = False
        # The line is redrawn on the clock's thread each second, and at each
        # step on the thread that tells of it (the main one in a run). The
        # lock lets one of them in at a time, so
        # that two drawings never mix, and none comes once the line is wiped.
        self._lock = threading.Lock()

    def begin(self) -> None:
        with self._lock:
            self._draw()
            self._waking = self._clock.call_later(1, self._each_second)

    def step(self, progress: Progress) -> None:
        with self._lock:
            self._doing = step_in_words(progress)
            self._last_step = self._clock.now()
            self._draw()

    def _each_second(self) -> None:
        with self._lock:
            if self._over:
                return
            self._draw()
            self._waking = self._clock.call_later(1, self._each_second)

    def end(self) -> None:
        with self._lock:
            self._over = True
            if self._waking is not None:
                self._waking.cancel()
            # "\r" takes the cursor back to the start of the line: spaces
            # wipe what is there, and a second "\r" goes back again. No more
            # spaces than fit, in case the window was made narrower.
            wipe = min(self._drawn, _width_of(self._window) - 1)
            self._window.write("\r" + " " * wipe + "\r")
            self._window.flush()
            self._drawn = 0

    def _draw(self) -> None:
        quiet = int(self._clock.now() - self._last_step)
        parts = (self._which_file, self._doing, f"no step for {_how_long(quiet)}")
        text = "  " + " | ".join(part for part in parts if part)
        # A line longer than the window would run on into a second line,
        # which "\r" cannot go back to; so it is cut to fit.
        fits = _width_of(self._window) - 1
        text = text[:fits]
        # Spaces wipe what is left of a longer line drawn before, as far as
        # the window now reaches.
        self._window.write("\r" + text + " " * (min(self._drawn, fits) - len(text)))
        self._window.flush()
        self._drawn = len(text)


def _how_long(seconds: int) -> str:
    """A time in words: "25 s", or "2 min 05 s"."""
    if seconds < 60:
        return f"{seconds} s"
    return f"{seconds // 60} min {seconds % 60:02d} s"


def _width_of(window: TextIO) -> int:
    """How many characters wide the terminal window is."""
    try:
        columns = os.get_terminal_size(window.fileno()).columns
    # `OSError` covers a window whose size cannot be read; something that is
    # not a file at all has no `fileno`, or one that says it is unsupported.
    except (AttributeError, OSError, ValueError):
        return WIDTH_IF_UNKNOWN
    # Some windows give their width as 0 when they do not know it.
    return columns if columns > 1 else WIDTH_IF_UNKNOWN
