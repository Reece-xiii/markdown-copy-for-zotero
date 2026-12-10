"""Reading a metadata header back out of a copy.

The tool writes a header as a line for each field, the value in the form JSON
gives it (see `library.metadata_header`). Obsidian lays the same header out
differently, and does so whenever a property is edited there: a list gets an
entry to a line, each after a hyphen; text loses its quotation marks where it
does not need them; a field with nothing in it is left empty; text of several
lines is written on lines of its own. Both layouts are YAML, the format
headers of this kind are written in.

This reader reads those two layouts and nothing more. It is not a full YAML
reader, and it does not guess: a header that holds anything else is given
back as not readable, and the tool then leaves that file alone. A wrong
reading would be worse than none.

`read` is the one function the rest of the tool uses.
"""

import json
import re

# The line that opens and closes a header.
FENCE = "---"

# The invisible mark some Windows programs put at the very start of a file.
# `chr` gives the character with that number; written so, it can be seen here.
MARK_AT_THE_START = chr(0xFEFF)

# What a text with no quotation marks around it stands for, when it is not text.
NOTHING = ("", "~", "null", "Null", "NULL")
TRUE = ("true", "True", "TRUE")
FALSE = ("false", "False", "FALSE")
# Digits that begin with a nought, such as 0042, are left as text: they are
# more likely a code than a number.
WHOLE_NUMBER = re.compile(r"[-+]?(0|[1-9][0-9]*)")
NUMBER_WITH_A_POINT = re.compile(r"[-+]?(0|[1-9][0-9]*)?\.[0-9]+([eE][-+]?[0-9]+)?")

# A character with which the name of a field cannot begin here.
NOT_THE_START_OF_A_NAME = " \t-\"'[]{}?:,&*!|>%@`"

# A character with which text that has no quotation marks cannot begin here.
# Each starts something neither the tool nor Obsidian writes in a header: a
# comment, a list or a set of named values on one line, a reference to
# another value, a note of the value's type, text folded to a width.
NOT_READ_HERE = "#[]{}&*!%@`|>"

# What a backslash and the character after it stand for inside double
# quotation marks, beyond the pairs JSON also knows. Obsidian writes a
# character that cannot be seen in this way.
YAML_ESCAPES = {
    "0": chr(0),
    "a": chr(7),
    "b": chr(8),
    "t": chr(9),
    "n": chr(10),
    "v": chr(11),
    "f": chr(12),
    "r": chr(13),
    "e": chr(27),
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": chr(0x85),
    "_": chr(0xA0),
    "L": chr(0x2028),
    "P": chr(0x2029),
}
# How many letters and digits follow \x, \u and \U to give a character's number.
DIGITS_AFTER = {"x": 2, "u": 4, "U": 8}


class _NotReadable(Exception):
    """Raised inside this file when the header holds something the reader does not read."""


def read(text: str) -> tuple[dict | None, str]:
    """Split a copy's text into the fields of its header and its body.

    The fields come back by name, in the order they are written. If there is
    no header, or the reader cannot read it, the fields are None and the body
    is the whole text.
    """
    lines = text.removeprefix(MARK_AT_THE_START).split("\n")
    if lines[0].rstrip() != FENCE:
        return None, text
    # The header ends at the next line that is three dashes and nothing more.
    # `enumerate` gives each line with its place in the list, and `next`
    # takes the first place that fits, or None if none does.
    closing = next(
        (place for place, line in enumerate(lines) if place > 0 and line.rstrip() == FENCE), None
    )
    if closing is None:
        return None, text
    # A line may end the Windows way, with one character more; `rstrip` drops it.
    header_lines = [line.rstrip("\r") for line in lines[1:closing]]
    try:
        fields = _fields(header_lines)
    except _NotReadable:
        return None, text
    return fields, "\n".join(lines[closing + 1 :])


def _fields(lines: list[str]) -> dict:
    fields: dict = {}
    place = 0
    while place < len(lines):
        line = lines[place]
        place += 1
        if not line.strip() or line.startswith("#"):
            continue  # an empty line, or a line that is a comment
        # A field starts at the very beginning of a line: its name, a colon,
        # and then its value or nothing. The name is the user's to choose for
        # a field of their own, in any language and with spaces in it; but a
        # line that begins with one of these characters begins something
        # else: a line set in from the margin, an entry of a list, a name in
        # quotation marks, a list or named values on one line, and the rest
        # of what YAML gives a meaning to at the start of a line.
        if line[0] in NOT_THE_START_OF_A_NAME:
            raise _NotReadable
        if line.rstrip().endswith(":") and ": " not in line:
            name, value = line.rstrip()[:-1], ""
        else:
            name, colon, value = line.partition(": ")
            if not colon:
                raise _NotReadable
        name, value = name.strip(), value.strip()
        if not name or name in fields:
            raise _NotReadable

        if value == "":
            # Nothing after the colon: the value is a list on the lines that
            # follow, each entry after a hyphen, or it is nothing at all.
            fields[name], place = _entries_of_a_list(lines, place)
        elif value[0] == "|":
            fields[name], place = _text_on_lines_of_its_own(value, lines, place)
        elif value[0] == "[":
            fields[name] = _list_in_brackets(value)
        else:
            fields[name] = _one_value(value)
    return fields


def _entries_of_a_list(lines: list[str], place: int) -> tuple[list | None, int]:
    """The entries of a list written one to a line, and the place of the line after it.

    Gives None, and the same place, when no entry follows.
    """
    entries = []
    while place < len(lines):
        entry = lines[place].strip()
        if entry == "-":
            entries.append(None)
        elif entry.startswith("- "):
            entries.append(_one_value(entry[2:].strip()))
        elif entry and lines[place][0] in (" ", "\t"):
            raise _NotReadable  # set in from the margin, and not an entry
        else:
            break  # an empty line, or the next field
        place += 1
    return (entries if entries else None), place


def _text_on_lines_of_its_own(opening: str, lines: list[str], place: int) -> tuple[str, int]:
    """A text written on the lines after its field's name, each set in from the margin.

    This is how Obsidian writes text of several lines: "|" after the name,
    and the text kept line for line below it. A "-" after the sign says that
    the text has no line end at its close, a "+" that it keeps every one it
    was written with; with neither it has exactly one. A digit says how far
    the lines are set in, for a text whose first line begins with a space.
    """
    # The sign, then the "-" or "+" and the digit in either order. Each pair
    # of round brackets is a "group", which `found.group(n)` gives back: the
    # first and the third are the "-" or "+", the second the digit.
    found = re.fullmatch(r"\|([-+]?)([1-9]?)([-+]?)", opening)
    if not found or (found.group(1) and found.group(3)):
        raise _NotReadable
    ending = found.group(1) or found.group(3)

    # The text is every following line that is empty or set in from the margin.
    taken = []
    while place < len(lines) and (not lines[place].strip() or lines[place][0] == " "):
        taken.append(lines[place])
        place += 1
    # How far it is set in is given as a digit, or else is how far the first
    # line with anything on it is.
    if found.group(2):
        set_in = int(found.group(2))
    else:
        first = next((line for line in taken if line.strip()), "")
        set_in = len(first) - len(first.lstrip(" "))
    if any(line.strip() and len(line) - len(line.lstrip(" ")) < set_in for line in taken):
        raise _NotReadable
    text_lines = [line[set_in:] if line.strip() else "" for line in taken]

    empty_at_the_end = 0
    while text_lines and text_lines[-1] == "":
        text_lines.pop()
        empty_at_the_end += 1
    text = "\n".join(text_lines)
    if ending == "-" or not text_lines:
        return text, place
    if ending == "+":
        return text + "\n" * (empty_at_the_end + 1), place
    return text + "\n", place


def _list_in_brackets(value: str) -> list:
    """A list written on one line in square brackets, as the tool writes it: in JSON's form."""
    try:
        entries = json.loads(value)
    except ValueError:
        raise _NotReadable from None
    if not isinstance(entries, list) or any(isinstance(entry, (list, dict)) for entry in entries):
        raise _NotReadable
    return entries


def _one_value(value: str):
    """A single value: a text, a number, true or false, or nothing (None)."""
    if value[:1] == '"':
        return _in_double_quotation_marks(value)
    if value[:1] == "'":
        # Inside single quotation marks only the mark itself is special: it
        # is written twice.
        if len(value) < 2 or not value.endswith("'"):
            raise _NotReadable
        inside = value[1:-1]
        if "'" in inside.replace("''", ""):
            raise _NotReadable
        return inside.replace("''", "'")

    # No quotation marks. Obsidian puts them round any text that holds what
    # follows, so text without them that holds it was written by hand, and
    # means something this reader does not read: a comment after " #", named
    # values after a colon, an entry of a list after a hyphen.
    if (
        value[:1] in tuple(NOT_READ_HERE)
        or " #" in value
        or ": " in value
        or value.endswith(":")
        or value == "-"
        or value.startswith("- ")
    ):
        raise _NotReadable
    if value in NOTHING:
        return None
    if value in TRUE or value in FALSE:
        return value in TRUE
    if WHOLE_NUMBER.fullmatch(value):
        return int(value)
    if NUMBER_WITH_A_POINT.fullmatch(value):
        return float(value)
    return value


def _in_double_quotation_marks(value: str) -> str:
    """A text in double quotation marks, with what its backslashes stand for put in."""
    # JSON's way of writing such a text is, with few exceptions, YAML's too.
    # strict=False lets a tab stand in the text as itself, which YAML allows.
    try:
        text = json.loads(value, strict=False)
    except ValueError:
        text = None
    if isinstance(text, str):
        return text

    if len(value) < 2 or not value.endswith('"'):
        raise _NotReadable
    inside = value[1:-1]
    text = ""
    place = 0
    while place < len(inside):
        character = inside[place]
        place += 1
        if character == '"':
            raise _NotReadable  # the text ended before the line did
        if character != "\\":
            text += character
            continue
        if place == len(inside):
            raise _NotReadable
        sign = inside[place]
        place += 1
        if sign in DIGITS_AFTER:
            digits = inside[place : place + DIGITS_AFTER[sign]]
            place += DIGITS_AFTER[sign]
            if len(digits) != DIGITS_AFTER[sign] or not re.fullmatch("[0-9a-fA-F]+", digits):
                raise _NotReadable
            # int(..., 16) reads the digits as a number written in sixteens.
            # A number that is no character at all is not readable either.
            try:
                text += chr(int(digits, 16))
            except ValueError:
                raise _NotReadable from None
        elif sign in YAML_ESCAPES:
            text += YAML_ESCAPES[sign]
        else:
            raise _NotReadable
    return text
