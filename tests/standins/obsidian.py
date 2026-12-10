"""A stand-in for Obsidian's way of writing a metadata header.

When a property is edited in Obsidian, Obsidian writes the whole header out
again in its own layout. What that layout is was read up on 5 December 2026,
in pasted examples on Obsidian's forum and in its changelog. The user then
checked in Obsidian itself, on four made-up copies, that the tool reads what
Obsidian writes (spec SQ-33). The rules this stand-in goes by:

- a list has an entry to a line, each after two spaces and a hyphen;
- a field with nothing in it is written as its name and a colon with
  nothing after. So is a list with nothing in it, by the forum's examples;
  the user saw such a list stay `[]`. The stand-in takes the harder case, the
  name alone; `[]` is what the tool itself writes;
- text has no quotation marks unless it needs them (it would otherwise read
  as a number, or it holds a colon and a space), and then double ones, or
  single ones if the text itself holds a double one;
- text of several lines is written after `|-`, each line set in two spaces;
- the order of the fields is kept, and the body is not touched.
"""

import json
import re


def as_obsidian_writes_it(header: dict) -> str:
    """The lines of a header as Obsidian lays them out, by the rules above."""
    lines = []
    for name, value in header.items():
        if value is None or value == []:
            lines.append(f"{name}:")
        elif isinstance(value, list):
            lines.append(f"{name}:")
            lines.extend(f"  - {_text_as_obsidian_writes_it(entry)}" for entry in value)
        elif isinstance(value, int):
            lines.append(f"{name}: {value}")
        elif "\n" in value:
            lines.append(f"{name}: |-")
            # An empty line inside the text is left empty, not set in.
            lines.extend(f"  {line}" if line else "" for line in value.split("\n"))
        else:
            lines.append(f"{name}: {_text_as_obsidian_writes_it(value)}")
    return "\n".join(lines)


def _text_as_obsidian_writes_it(text: str) -> str:
    needs_quotation_marks = (
        text == ""
        or re.fullmatch(r"[-+]?[0-9.]+", text)
        or text in ("true", "false", "null")
        or ": " in text
        or " #" in text
        or text[0] in "[]{}\"'#&*!|>%@`- "
        or text[-1] in ": "
    )
    if not needs_quotation_marks:
        return text
    if '"' in text and "'" not in text:
        return f"'{text}'"
    return json.dumps(text, ensure_ascii=False)
