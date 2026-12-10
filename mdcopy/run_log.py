"""The log of a run: a plain text file in the tool data folder.

Each run of `mdcopy convert` gets a log of its own, named for the day and time
it started. The log holds everything the command printed, each line with the
time of day in front of it, and the full details of any failure nobody
foresaw. Every line is put in the file the moment it is written, so the log of
a run that was interrupted, or killed, is whole up to that moment.
"""

import datetime
import io
from pathlib import Path
from typing import TextIO

from mdcopy.problems import Problem

LOGS_FOLDER_NAME = "logs"


class RunLog:
    def __init__(self, data_folder: Path):
        folder = data_folder / LOGS_FOLDER_NAME
        started = datetime.datetime.now()
        # Written as 2026-12-05 21.05.33: a colon cannot be in a file name on Windows.
        name = f"convert {started:%Y-%m-%d %H.%M.%S}"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            self.file = folder / f"{name}.log"
            number = 1
            while True:
                try:
                    # "x" makes a new file and refuses if the name is taken, as
                    # it is when two runs start within the same second.
                    self.file.open("x", encoding="utf-8").close()
                    break
                except FileExistsError:
                    number += 1
                    self.file = folder / f"{name} ({number}).log"
        except OSError as error:
            raise Problem(
                "The tool cannot write the log of this run.\n"
                f"  {folder}\n"
                f"  {error}"
            ) from None

    def write(self, text: str) -> None:
        """Add this text to the log, each of its lines with the time of day in front."""
        now = datetime.datetime.now()
        # "a" adds to the end of the file. It is opened and closed each time,
        # so nothing waits in memory if the run is cut short.
        # errors="backslashreplace": a character that cannot be written to a
        # file, such as half of one that has lost its other half, is written
        # as its number (\ud83d) and stops nothing.
        with self.file.open("a", encoding="utf-8", errors="backslashreplace") as log:
            # `splitlines` gives no lines at all for an empty text; `or [""]`
            # makes that one empty line, so that it still gets its time.
            for line in text.splitlines() or [""]:
                log.write(f"{now:%H:%M:%S}  {line}\n")

    def also(self, stream: TextIO) -> TextIO:
        """A stand-in for `stream`: what is printed to it goes to `stream` and into the log."""
        return _AlsoLogged(stream, self)


class _AlsoLogged(io.TextIOBase):
    """Passes on everything printed to it, and gives each finished line to the log.

    `io.TextIOBase` is Python's pattern for anything text can be printed to.
    Building on it means `print(..., file=...)` accepts this as it accepts the
    screen; only `write` and `flush` need to be said here.
    """

    def __init__(self, stream: TextIO, log: RunLog):
        self._stream = stream
        self._log = log
        self._line_so_far = ""

    def write(self, text: str) -> int:
        self._stream.write(text)
        # `print` hands over a line in pieces. The log gets it once its end has come.
        self._line_so_far += text
        while "\n" in self._line_so_far:
            line, _, self._line_so_far = self._line_so_far.partition("\n")
            self._log.write(line)
        return len(text)

    def flush(self) -> None:
        # A question to the user ends without a new line and is flushed so
        # that it shows at once. It is a whole line as far as the log goes.
        self._stream.flush()
        if self._line_so_far:
            self._log.write(self._line_so_far)
            self._line_so_far = ""
