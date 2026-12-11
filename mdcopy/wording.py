"""The forms that everything the tool prints keeps to (spec SQ-46).

Things of one kind look and read the same everywhere, so the few forms are
written once, here, and the commands, `doctor` and the install script all
use them:

- a line fits a window 80 characters wide, unless it holds a path or a web
  address, which is never broken (`fitting`);
- a file is the PDF or EPUB in Zotero, a copy is its Markdown (`files`,
  `copies`);
- a question that is answered yes or no ends "[Y/n]" where Enter means yes
  and "[y/N]" where Enter means no; a question that asks for a value ends
  with what Enter gives, in brackets (`yes_or_no`, `for_a_value`);
- a line that says what to do reads "To ...: ..." and has no full stop
  (`to`), and stands two spaces in from the line it belongs to, in a report
  as under a stop (`what_to_do`; `fitting` does it for a line of a reason);
- a wait is announced as "About half a minute." (`ABOUT_HALF_A_MINUTE`).

This module needs nothing but Python's own library: the install script runs
it before anything else is installed.
"""

import re
import textwrap

# The longest line: one short of 80, so that no window breaks it.
WIDTH = 79

ABOUT_HALF_A_MINUTE = "About half a minute."
ABOUT_A_MINUTE = "About a minute."


# What tells a path or a web address in a line: a backslash; "://"; or a
# stroke that begins a word and is followed by a letter, as in "/home/you" or
# "~/copies". A stroke inside a word, as in "Mbit/s" or "and/or", is not one.
_A_PATH_OR_AN_ADDRESS = re.compile(r"""\\|://|(?:^|[\s"'(])[~.]{0,2}/\w""")


# How far a line that says what to do stands in from the line it belongs to.
IN = "  "

# How such a line is told among the lines of a text: "To free some: ...".
_SAYS_WHAT_TO_DO = re.compile(r"To [a-z][^:]*: \S")


def fitting(text: str, indent: str = "") -> list[str]:
    """The text as lines that fit the window, each after `indent`.

    The text's own line ends are kept, and an empty line is left out. A line
    that holds a path or a web address is left whole however long it is: it
    is copied from the window as it stands. A line that says what to do
    stands two spaces further in than the rest, which it belongs to.
    """
    lines = []
    for line in text.splitlines():
        if not line.strip():
            continue
        its_indent = indent + IN if _SAYS_WHAT_TO_DO.match(line) else indent
        if _A_PATH_OR_AN_ADDRESS.search(line) or len(its_indent) + len(line) <= WIDTH:
            lines.append(its_indent + line)
        else:
            lines += textwrap.wrap(
                line,
                WIDTH,
                initial_indent=its_indent,
                subsequent_indent=its_indent,
                break_long_words=False,
                break_on_hyphens=False,
            )
    return lines


def to(aim: str, what_to_do: str) -> str:
    """A line that says what to do: "To set it: mdcopy settings library_folder ..."."""
    return f"To {aim}: {what_to_do}"


def what_to_do(aim: str, the_doing: str) -> str:
    """A line that says what to do, as it stands under the line it belongs to: two spaces in."""
    return IN + to(aim, the_doing)


def files(count: int) -> str:
    """ "1 file", "2 files": the number with its word. The comma in `:,` writes 1500 as 1,500."""
    return f"{count:,} file" if count == 1 else f"{count:,} files"


def copies(count: int) -> str:
    """ "1 Markdown copy", "2 Markdown copies"."""
    return f"{count:,} Markdown copy" if count == 1 else f"{count:,} Markdown copies"


def yes_or_no(question: str, *, enter_means_yes: bool) -> str:
    """A question answered yes or no, as it is put: "Go on? [y/N] "."""
    return f"{question} [{'Y/n' if enter_means_yes else 'y/N'}] "


def answer_to_yes_or_no(typed: str, *, enter_means_yes: bool) -> bool | None:
    """What was typed, as yes (True) or no (False); None if it is neither.

    y, yes, n and no count, in capitals or not; nothing typed is what Enter means.
    """
    typed = typed.strip().casefold()
    if not typed:
        return enter_means_yes
    if typed in ("y", "yes"):
        return True
    if typed in ("n", "no"):
        return False
    return None


# What an answer that is neither yes nor no is told, before the same question
# again: in `convert` and in the install script alike (the user, 11 December 2026).
ANSWER_Y_OR_N = "Answer y or n."


def for_a_value(question: str, on_enter: object) -> str:
    """A question that asks for a value, as it is put: "Library folder? [C:\\...] "."""
    return f"{question} [{on_enter}] "
