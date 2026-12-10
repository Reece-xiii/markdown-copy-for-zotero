"""Noise cleaning: the two kinds of noise the tool takes out of the engine's text (spec section C).

1. A line made of `#` signs alone, or of `#` signs followed by nothing but
   punctuation, is removed. A heading that has words is never touched.
2. A dot leader, a row of five dots or more that runs to a page number at the
   end of a line, is removed and the page number kept, but only on a page
   where three lines at least end so: in practice, a contents page that uses
   dots (the user, 6 December 2026; spec SQ-37). On any other page nothing of
   the kind is touched. An ellipsis, and a row of dots anywhere else, stay.

How many of each kind were removed from a copy goes into its warnings.
Nothing else is removed. The tool promises a converted copy, not a clean one.
"""

import re
from dataclasses import dataclass
from typing import Sequence

from mdcopy import printed_pages

# A line of `#` signs and nothing after them but punctuation and spaces.
# Punctuation is told here as what is not a letter or a digit: `\W` is
# anything but a letter, a digit or `_`, in any script, and `_` is added.
HASH_SIGNS_ONLY = re.compile(r"#+[\W_]*")

# A row of five dots or more, which may have a space between each two, then
# a word at the end of the line, which is kept. `(?: ?\.){4,}` is four dots
# or more, each after an optional space. The leader is one only if the word
# is a page number (`_dot_leader_in`).
DOT_LEADER = re.compile(r" *\.(?: ?\.){4,} *(\w+) *$")

# How many lines of a page must end in a dot leader for the page to count as
# a contents page, the only kind on which dot leaders are removed. With fewer,
# a row of dots is more likely an author's ellipsis before a note number, or
# a figure. The user chose three on 6 December 2026.
FEWEST_DOT_LEADERS_ON_A_CONTENTS_PAGE = 3


@dataclass(frozen=True)
class Cleaned:
    """A page's text with its noise removed, and how much of each kind was removed."""

    text: str
    lines_of_hash_signs: int
    dot_leaders: int


def clean(text: str) -> Cleaned:
    """The page's text with its noise removed."""
    lines = text.split("\n")
    # `sum` counts the lines for which the test after it holds.
    on_a_contents_page = (
        sum(_dot_leader_in(line) is not None for line in lines)
        >= FEWEST_DOT_LEADERS_ON_A_CONTENTS_PAGE
    )
    kept: list[str] = []
    lines_of_hash_signs = dot_leaders = 0
    # A line removed from between two empty lines would leave two empty
    # lines in a row, so the empty line after it goes with it. (Empty lines
    # at the head and foot of a page are dropped by the writer.)
    drop_an_empty_line = False
    for line in lines:
        if drop_an_empty_line and line == "":
            drop_an_empty_line = False
            continue
        drop_an_empty_line = False
        if HASH_SIGNS_ONLY.fullmatch(line):
            lines_of_hash_signs += 1
            drop_an_empty_line = bool(kept) and kept[-1] == ""
            continue
        leader = _dot_leader_in(line) if on_a_contents_page else None
        if leader:
            dot_leaders += 1
            before, page_number = line[: leader.start()], leader.group(1)
            # The leader becomes one space, or nothing if the line was all leader.
            line = f"{before} {page_number}" if before else page_number
        kept.append(line)
    return Cleaned("\n".join(kept), lines_of_hash_signs, dot_leaders)


def _dot_leader_in(line: str) -> re.Match | None:
    """The dot leader at the end of the line, with its page number, if it has one; None if not.

    The page number is arabic digits, or a roman numeral told as printed page
    numbers are read (spec CH-42), so that a word such as "mix" or "did" is
    not taken for one.
    """
    leader = DOT_LEADER.search(line)
    if leader is None:
        return None
    word = leader.group(1)
    if re.fullmatch("[0-9]+", word) or printed_pages.is_a_roman_numeral(word):
        return leader
    return None


def warnings(pages: Sequence[Cleaned]) -> list[str]:
    """What the copy's warnings say of the noise removed from these pages, its pages.

    One warning for each kind of which anything was removed, giving the number.
    Dot leaders are removed three at least at a time, so their count is never one.
    """
    found = []
    lines = sum(page.lines_of_hash_signs for page in pages)
    if lines:
        found.append(
            f"Noise cleaning removed {lines} {'line' if lines == 1 else 'lines'} "
            "of # signs with no words."
        )
    leaders = sum(page.dot_leaders for page in pages)
    if leaders:
        found.append(f"Noise cleaning removed {leaders} dot leaders and kept their page numbers.")
    return found
