"""Runaway loops: text the engine invented by repeating itself (spec section C).

Within one line, a cycle of one to five words that comes ten times or more
back to back is a loop. Its first cycle is kept and the rest is cut, with a
comment at the place, unless it stands in a formula; nothing else on the page
is changed. Each loop found
becomes one of the copy's warnings, which names the physical page, the phrase
and the count, and says it was cut.

What counts as a word: a run of letters or digits, in any script. Case does
not count, so "Notes notes" is one word twice. Punctuation and markup tags
between words are passed over, so a loop of `\\command 6` is found as the
words "command 6".
"""

import re
from dataclasses import dataclass

# The fewest times back to back that make a loop, and the longest cycle, in
# words. Both are the user's (4 December 2026). The most a real page in the
# test PDFs repeated a run of three words was 11 times, but not back to back;
# the known loops repeat theirs 61 times and more.
FEWEST_TIMES = 10
LONGEST_CYCLE = 5

# A word: letters or digits. `[^\W_]` is a letter or a digit in any script
# (`\W` is anything else, and `_` is taken out by hand).
WORD = re.compile(r"[^\W_]+")

# A markup tag, such as <br> or <sup>, which is not words.
TAG = re.compile(r"<[^<>]*>")


@dataclass(frozen=True)
class Loop:
    """One loop found on a page."""

    physical_page: int
    phrase: str  # one cycle, as it stands in the text
    times: int  # how many times it comes back to back
    was_cut: bool  # False for a loop that stands in a formula


def cut(physical_page: int, text: str) -> tuple[str, list[Loop]]:
    """The page's text with each loop cut after its first cycle, and every loop, in the order they come.

    What is cut runs from the end of the first cycle to the end of the last
    repetition, and a comment takes its place. The rest of the line stays as
    it was, the stray words before and after the loop included.

    A loop that stands in a formula, wholly or in part, is left as it is:
    real mathematics can hold the same entry ten times running, and cut, it
    would be a broken or wrong formula.
    """
    lines = []
    loops = []
    in_a_display_formula = False
    for line in text.split("\n"):
        formulas, in_a_display_formula = _formulas(line, in_a_display_formula)
        found = [
            each
            for offset, stretch in _stretches(line)
            for each in _in_stretch(stretch, offset)
        ]
        line_loops = [
            Loop(physical_page, each.phrase, each.times, not _in_a_formula(each, formulas))
            for each in found
        ]
        loops += line_loops
        # From right to left, so that each cut leaves the places of the ones
        # before it as they were.
        for each, loop in reversed(list(zip(found, line_loops))):
            if loop.was_cut:
                line = line[: each.cut_from] + _comment(loop) + line[each.cut_to :]
        lines.append(line)
    return "\n".join(lines), loops


def _comment(loop: Loop) -> str:
    """What stands where a loop was cut, after its first cycle."""
    return f" <!-- Runaway repetition cut: {loop.times - 1} more times -->"


@dataclass(frozen=True)
class _Found:
    """A loop found in a line: its first cycle as written, how many times it
    comes, where it begins, and the stretch that a cut removes, from
    `cut_from` up to `cut_to`. Each place is counted in the line."""

    phrase: str
    times: int
    begins: int
    cut_from: int
    cut_to: int


def _formulas(line: str, in_a_display_formula: bool) -> tuple[list[tuple[int, int]], bool]:
    """Where the formulas are in a line, as (from, up to) places, and whether a display formula goes on into the next line.

    The engine writes a formula inside a line between `$` and `$`, and one
    set on lines of its own between `$$` and `$$`. A dollar sign after a
    backslash (`\\$`) is a dollar sign, not the start or end of a formula. A
    formula inside a line that does not close on that line is none; a display
    formula runs on until its closing `$$`, or to the end of the page.
    """
    formulas = []
    display_from = 0 if in_a_display_formula else None
    inline_from = None
    place = 0
    while place < len(line):
        if line[place] == "\\":
            place += 2
            continue
        if line[place] == "$":
            if display_from is not None:
                if line.startswith("$$", place):
                    formulas.append((display_from, place + 2))
                    display_from = None
                    place += 2
                    continue
            elif inline_from is not None:
                formulas.append((inline_from, place + 1))
                inline_from = None
            elif line.startswith("$$", place):
                display_from = place
                place += 2
                continue
            else:
                inline_from = place
        place += 1
    if display_from is not None:
        formulas.append((display_from, len(line)))
    return formulas, display_from is not None


def _in_a_formula(found: _Found, formulas: list[tuple[int, int]]) -> bool:
    """Whether any part of the loop, from its first word to its last, stands in a formula."""
    return any(found.begins < up_to and from_ < found.cut_to for from_, up_to in formulas)


def _stretches(line: str) -> list[tuple[int, str]]:
    """The stretches of a line that are looked at one by one, each with where it begins in the line: the cells of a table row, or the whole line.

    A row of a Markdown table begins with `|`. A row with the same mark in
    twelve cells is a loop if read as one line, and it is on the page; every
    loop the engine was seen to make in a table ran inside one cell (spec CH-44).
    """
    if not line.lstrip().startswith("|"):
        return [(0, line)]
    stretches = []
    offset = 0
    for cell in line.split("|"):
        stretches.append((offset, cell))
        offset += len(cell) + 1
    return stretches


def _in_stretch(stretch: str, offset: int) -> list[_Found]:
    """Every loop in one line, or one cell of a table row, from left to right.

    `offset` is where the stretch begins in its line. At each word, the
    shortest cycle that starts there and comes ten times running is the
    loop; the search then goes on after its last repetition.
    """
    # Each markup tag is covered by as many spaces, so that the words keep
    # their places in the text and the phrase can be cut out of it as written.
    words = list(WORD.finditer(TAG.sub(lambda tag: " " * len(tag.group()), stretch)))
    compared = [word.group().lower() for word in words]
    found = []
    start = 0
    while start < len(words):
        length = _shortest_cycle_at(compared, start)
        if length is None:
            start += 1
            continue
        times = _times_running(compared, start, length)
        first_cycle_ends = words[start + length - 1].end()
        # The phrase is the first cycle as it is written, from the start of
        # its first word to the end of its last.
        phrase = stretch[words[start].start() : first_cycle_ends]
        found.append(
            _Found(
                phrase,
                times,
                offset + words[start].start(),
                offset + first_cycle_ends,
                offset + words[start + length * times - 1].end(),
            )
        )
        start += length * times
    return found


def _shortest_cycle_at(compared: list[str], start: int) -> int | None:
    """The length of the shortest cycle that starts at this word and makes a loop; None if none does.

    The shortest is taken so that "notes" 256 times is reported as one word
    256 times, not as two words 128 times.
    """
    for length in range(1, LONGEST_CYCLE + 1):
        if _times_running(compared, start, length) >= FEWEST_TIMES:
            return length
    return None


def _times_running(compared: list[str], start: int, length: int) -> int:
    """How many times the cycle of this many words, from this word on, comes back to back."""
    cycle = compared[start : start + length]
    times = 1
    while compared[start + times * length : start + (times + 1) * length] == cycle:
        times += 1
    return times


# How each warning of a loop begins. `mdcopy status` knows such a warning by it.
WARNING_BEGINS = "Runaway repetition on physical page "


def warning(loop: Loop) -> str:
    """What the copy's warnings say of one loop."""
    if loop.was_cut:
        what_was_done = "All but the first were cut."
    else:
        what_was_done = "It stands in a formula and was not cut."
    return f'{WARNING_BEGINS}{loop.physical_page}: "{loop.phrase}", {loop.times} times running. {what_was_done}'


def is_a_warning_of_one(warning: str) -> bool:
    """Whether a warning in a copy's header is one of a runaway loop."""
    return warning.startswith(WARNING_BEGINS)
