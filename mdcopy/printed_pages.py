"""Printed page numbers: which pages of a PDF may be marked with the number printed on them.

A wrong number is worse than a missing one. The engine supplies none; it only
gives the text of each page's running header and footer, and of its edge
lines, and this file decides what in that text is a page number that can be
trusted. Nothing is ever read from a page's body: a footnote's number at the
foot of a page is not the page's.

The test is the *run*: pages whose numbers rise by exactly one for each
physical page. A number that is on a page's edge for another reason, the
year of a volume or the number of a figure, does not rise with the pages
around it, and is not written. The rules, in the order they are applied:

1. What counts as a number: digits, or a roman numeral, standing by
   themselves (`A_NUMBER`, `A_ROMAN_NUMERAL`).
2. A number that is read again a page or two before or after does not
   move on with the pages, and is not a page number.
3. Where the running header and footer then hold no number, the page's
   edge lines are searched.
4. Numbers of one kind that rise with the pages are a run, if there are
   three of them at least. A single number at the end of a run does not
   carry it across pages that were numbered otherwise.
5. Of two runs over the same pages, the one with more read numbers is
   written; if they have as many, neither is.
6. Inside a run, a page with no read number gets an inferred one. Before
   its first read number and after its last, nothing is written.

The spec has them in section C, and what this file chose beyond it as CH-42.
"""

import re
from dataclasses import dataclass
from typing import Sequence

from mdcopy.engine import PageResult
from mdcopy.library import PrintedPage

# A number standing by itself: one to five digits, the first not a nought,
# with no letter or digit against them. `(?<!\w)` and `(?!\w)` say "not
# straight after, and not straight before, a letter or a digit". The other
# two brackets leave out a number that is joined to another by a full stop,
# a comma, a colon or a slash: the parts of a section number (3.1), of a
# time (9:11), of a date (21/3) and of a large number (4,101) are not
# numbers standing by themselves.
A_NUMBER = re.compile(r"(?<!\w)(?<!\d[.,:/])[1-9][0-9]{0,4}(?!\w)(?![.,:/]\d)")
# A roman numeral standing by itself, all in small letters or all in
# capitals. Only the letters up to c are taken, which reach 399: the pages
# before a book's first chapter are numbered so, and they are never that
# many. Leaving out d and m keeps "MD", "DC" and words such as "mix" from
# being taken for numerals.
A_ROMAN_NUMERAL = re.compile(r"(?<!\w)(?:[ivxlc]+|[IVXLC]+)(?!\w)")
LARGEST_ROMAN_NUMERAL = 399
# What each part of a roman numeral is worth, from the largest down.
ROMAN_PARTS = (
    (100, "c"),
    (90, "xc"),
    (50, "l"),
    (40, "xl"),
    (10, "x"),
    (9, "ix"),
    (5, "v"),
    (4, "iv"),
    (1, "i"),
)


# How many numbers have to be read for them to count as a run. With two, a
# chance pair passes for page numbers: two plates in a row, two years, two
# numbered headings. With three, a document in which only two page numbers
# were read gets none. The user chose three on 5 December 2026.
FEWEST_READ_NUMBERS_IN_A_RUN = 3


@dataclass(frozen=True)
class _Run:
    """Pages whose read numbers rise by exactly one for each physical page.

    They need not be next to each other: two read numbers belong to one run
    when the later is greater by exactly the number of physical pages
    between them. Put another way, every number of a run is the same
    distance ahead of its page's place in the PDF.

    A run is of roman numerals or of arabic numbers, never of both: the
    pages before a book's first chapter are numbered by themselves.
    """

    in_roman: bool  # whether its numbers are roman numerals
    ahead: int  # how far each number is ahead of its physical page: page 170 on physical page 190 is -20
    read_on: dict[int, str]  # the numbers read, as they were read, by physical page

    @property
    def first(self) -> int:
        """The physical page of its first read number."""
        return min(self.read_on)

    @property
    def last(self) -> int:
        """The physical page of its last read number."""
        return max(self.read_on)

    def number_of(self, physical_page: int) -> str:
        """The number the run gives a page on which none was read, written as the run's own are."""
        number = physical_page + self.ahead
        if not self.in_roman:
            return str(number)
        # In capitals if the run's first numeral was read in capitals.
        in_capitals = self.read_on[self.first].isupper()
        return _roman(number).upper() if in_capitals else _roman(number)

    def claims_pages_of(self, other: "_Run") -> bool:
        """Whether the two runs reach over some of the same physical pages."""
        return self.first <= other.last and other.first <= self.last


def trusted_numbers(pages: Sequence[PageResult]) -> dict[int, PrintedPage]:
    """The printed page number of each page that has one that can be trusted, by physical page."""
    trusted = {}
    for run in _runs_that_stand(_runs_among(pages)):
        # Every page from the run's first read number to its last has its
        # number: the one read on it, or else the one the count gives it,
        # which is marked as inferred. The run is never carried further, in
        # either direction.
        for physical_page in range(run.first, run.last + 1):
            if physical_page in run.read_on:
                trusted[physical_page] = PrintedPage(run.read_on[physical_page])
            else:
                trusted[physical_page] = PrintedPage(run.number_of(physical_page), inferred=True)
    return trusted


def _runs_that_stand(runs: list[_Run]) -> list[_Run]:
    """The runs whose numbers are written, out of all that were found.

    Two runs over the same pages cannot both be the book's page numbers. The
    one with more read numbers stands and the other does not. Where two have
    as many, neither is written, because nothing says which is right; they
    are still in the way of any weaker run on those pages. A run that lost
    to a stronger one is out, and is in nobody's way.
    """
    standing: list[_Run] = []
    undecided: list[_Run] = []  # as strong as a rival: not written, but not out either
    # From the most read numbers down. The braces make a set, which holds
    # each count once.
    for count in sorted({len(run.read_on) for run in runs}, reverse=True):
        not_beaten = [
            run
            for run in runs
            if len(run.read_on) == count
            and not any(run.claims_pages_of(stronger) for stronger in standing + undecided)
        ]
        for run in not_beaten:
            has_an_equal = any(
                other is not run and run.claims_pages_of(other) for other in not_beaten
            )
            if has_an_equal:
                undecided.append(run)
            else:
                standing.append(run)
    return standing


def _runs_among(pages: Sequence[PageResult]) -> list[_Run]:
    """Every run that the numbers read on these pages make."""
    # The pages on which a number was read, gathered by the kind of number
    # and by how far it is ahead of the page's place in the PDF: the numbers
    # of a run are all of one kind and at one distance.
    read_on: dict[tuple[bool, int], dict[int, str]] = {}  # then by physical page
    for page, numbers in _numbers_that_may_be_page_numbers(pages):
        for number in numbers:
            ahead = number.value - page.physical_page
            # `setdefault` gives the entry for this kind and distance,
            # making an empty one first if there is none yet.
            read_on.setdefault((number.in_roman, ahead), {})[page.physical_page] = number.as_read
    runs = []
    for kind_and_distance, numbers in read_on.items():
        elsewhere = [
            set(others) for other, others in read_on.items() if other != kind_and_distance
        ]
        its_pages = _without_a_stray_end(sorted(numbers), elsewhere)
        # One number, or two, are no run: too little vouches for them.
        if len(its_pages) >= FEWEST_READ_NUMBERS_IN_A_RUN:
            in_roman, ahead = kind_and_distance
            runs.append(_Run(in_roman, ahead, {page: numbers[page] for page in its_pages}))
    return runs


def _without_a_stray_end(read_on: list[int], elsewhere: list[set[int]]) -> list[int]:
    """The pages of one numbering, without a single number at either end that stands apart.

    `read_on` is the physical pages on which numbers at one distance were
    read, in order; `elsewhere` is the same for every other distance.

    Read numbers that fit each other are one run whatever the pages between
    them carry. That is right where the engine lost a stretch of running
    headers, and it is how a page whose own number was misread gets its
    number back. But a single number at the end of a run, with a number of
    another numbering read between it and the rest, is a chance fit, if
    that other numbering is one that was read often enough to be a run
    itself: a stray or misread number on a later page, or a letter such as
    the X of a name that happens to be a numeral. It does not carry the run
    across pages that were numbered otherwise.
    """

    def numbered_otherwise_between(before: int, after: int) -> bool:
        return any(
            len(others) >= FEWEST_READ_NUMBERS_IN_A_RUN
            and any(before < page < after for page in others)
            for others in elsewhere
        )

    its_pages = list(read_on)
    # [-2] and [-1] are the last two; [:-1] is all but the last, [1:] all but the first.
    if len(its_pages) >= 2 and numbered_otherwise_between(its_pages[-2], its_pages[-1]):
        its_pages = its_pages[:-1]
    if len(its_pages) >= 2 and numbered_otherwise_between(its_pages[0], its_pages[1]):
        its_pages = its_pages[1:]
    return its_pages


def _numbers_that_may_be_page_numbers(
    pages: Sequence[PageResult],
) -> list[tuple[PageResult, list["_Number"]]]:
    """Each page with the numbers read on it that may be its page number.

    Every number in the text is looked at: the volume of a journal or the
    number of a chapter may stand beside the page's own. Which one is the
    page number shows in the run it belongs to.
    """
    in_running_text = [
        _numbers_in(" ".join(running.text for running in page.running_text)) for page in pages
    ]
    in_edge_lines = [
        _numbers_in(" ".join(line.text for line in page.edge_lines)) for page in pages
    ]
    # What was read on each physical page, in either place. The braces make
    # a set, which holds each number once.
    read_on = {
        page.physical_page: {(number.in_roman, number.value) for number in running + edge}
        for page, running, edge in zip(pages, in_running_text, in_edge_lines)
    }

    def moving_on(numbers: list[_Number], physical_page: int) -> list[_Number]:
        """These numbers without the ones that are read again a page or two before or after.

        A page number moves on with every page. A number that comes back on
        the next page, or on the one after, as a running header does that
        stands on every second page, is something else: a chapter's number,
        a volume's, a year.
        """
        nearby = set()
        for distance in (-2, -1, 1, 2):
            # `.get` gives an empty set for a page that is not there.
            nearby.update(read_on.get(physical_page + distance, set()))
        return [number for number in numbers if (number.in_roman, number.value) not in nearby]

    found = []
    for page, running, edge in zip(pages, in_running_text, in_edge_lines):
        numbers = moving_on(running, page.physical_page)
        if not numbers:
            # The running header and footer hold no number, or the engine
            # found neither. Then the page's edge lines are searched: the
            # engine may have taken the running header for ordinary text.
            numbers = moving_on(edge, page.physical_page)
        found.append((page, numbers))
    return found


@dataclass(frozen=True)
class _Number:
    """A number found in a text."""

    as_read: str  # as it stands in the text: "170", "xi"
    value: int  # what it is worth: 170, 11
    in_roman: bool  # whether it is a roman numeral


def _numbers_in(text: str) -> list[_Number]:
    """Every number in a text, arabic or roman."""
    numbers = [_Number(number, int(number), in_roman=False) for number in A_NUMBER.findall(text)]
    for numeral in A_ROMAN_NUMERAL.findall(text):
        value = _value_of_roman(numeral)
        if value is not None:
            numbers.append(_Number(numeral, value, in_roman=True))
    return numbers


def is_a_roman_numeral(text: str) -> bool:
    """Whether the text is a roman numeral that could number a page, by the rules of this file.

    Noise cleaning asks this of what a dot leader runs to.
    """
    return A_ROMAN_NUMERAL.fullmatch(text) is not None and _value_of_roman(text) is not None


def _roman(number: int) -> str:
    """The number as a roman numeral in small letters: 14 is "xiv"."""
    numeral = ""
    for worth, letters in ROMAN_PARTS:
        while number >= worth:
            numeral += letters
            number -= worth
    return numeral


def _value_of_roman(numeral: str) -> int | None:
    """What a roman numeral is worth. None if the letters are not a numeral written the usual way.

    `numeral` is letters that `A_ROMAN_NUMERAL` found: none but i, v, x, l and c.
    """
    worth_of = {letters: worth for worth, letters in ROMAN_PARTS if len(letters) == 1}
    letters = numeral.lower()
    value = 0
    # A letter worth less than the one after it is taken away, as the i in
    # "ix"; any other is added. `zip` pairs each letter with the next one.
    for letter, following in zip(letters, letters[1:] + " "):
        if following != " " and worth_of[letter] < worth_of[following]:
            value -= worth_of[letter]
        else:
            value += worth_of[letter]
    # Letters such as "iiii", "vx" or "cccc" add up to something too, but
    # nobody numbers a page so. Only a numeral that is written as this file
    # would write its value counts, and none beyond what these letters reach.
    written_the_usual_way = 0 < value <= LARGEST_ROMAN_NUMERAL and _roman(value) == letters
    return value if written_the_usual_way else None
