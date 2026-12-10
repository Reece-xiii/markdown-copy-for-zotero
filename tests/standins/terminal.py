"""A stand-in for a terminal window: what a run prints to it, and what the window then shows.

A program can ask whether its output goes to a terminal window (`isatty`).
This stand-in says yes, and keeps everything printed to it, as a text.

In a terminal window, "\r" (a carriage return) moves the cursor back to the
start of the line, so that what is printed next is written over it. That is
how one line is rewritten in place. `screen` works out what the window shows
in the end; `versions_of_the_line` lists every text the line was drawn as.
"""

import io


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


class Keyboard(io.StringIO):
    """What the user types at a terminal window, each answer ending with "\n" for the Enter key.

    A program can ask whether its input comes from a keyboard too, and this
    says yes. When everything typed has been read, the next reading finds
    nothing, as it does when the window is closed.

    Given the `window` it belongs to, it shows there what is typed, Enter
    included, as a terminal window does: so what a test reads is what the
    user saw, the answers too.
    """

    def __init__(self, typed: str, window: io.StringIO | None = None):
        super().__init__(typed)
        self._window = window

    def isatty(self) -> bool:
        return True

    def readline(self, *args) -> str:
        line = super().readline(*args)
        if self._window is not None:
            self._window.write(line)
        return line


def screen(printed: str) -> list[str]:
    """The lines the window shows once everything printed has been printed, trailing spaces left out."""
    lines: list[str] = []
    line: list[str] = []
    column = 0
    for character in printed:
        if character == "\n":
            lines.append("".join(line).rstrip())
            line, column = [], 0
        elif character == "\r":
            column = 0
        else:
            if column < len(line):
                line[column] = character
            else:
                line.append(character)
            column += 1
    if line:
        lines.append("".join(line).rstrip())
    return lines


def versions_of_the_line(printed: str) -> list[str]:
    """Each text a line was drawn as after a carriage return, in order, trailing spaces left out.

    Only what is drawn after a carriage return counts: the lines printed in
    the ordinary way are not versions of a line rewritten in place.
    """
    versions = []
    for drawn in printed.split("\r")[1:]:
        text = drawn.split("\n")[0].rstrip()
        if text:
            versions.append(text)
    return versions
