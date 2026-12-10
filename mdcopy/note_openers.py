"""Note openers: every note opener the engine marked as a superscript is written in one shape (spec section C).

The shape is `<sup>1</sup>`, a space, then the note's text. A note opener is a
superscript number at the start of a line.

The engine breaks some openers in fixed ways, and each is put right:

- a full stop after the number, inside the superscript (`<sup>1.</sup>`): it
  belongs to the opener, and the one shape has none;
- the first character of the note's text pulled into the superscript, an
  opening bracket (`<sup>2. [</sup>Ada]`), or a quotation mark the engine
  wrote as `&quot;` and broke in two (`<sup>7. &</sup>quot;Bells`): it goes
  back to the start of the text, as the character it was;
- a superscript wrapped round escaped superscript markup
  (`<sup>&</sup>lt;sup>1</sup>Harbour`): the markup is taken for what it is.

Any other superscript at the start of a line is left as it is.
"""

import re

# A line that begins with a superscript number. After the number there may
# be a full stop; `([^<]*)` is whatever else the engine put inside the
# superscript, and `(.*)` the rest of the line.
OPENER = re.compile(r"<sup>(\d+)\.?[ \t]*([^<]*)</sup>(.*)")

# A superscript wrapped round escaped superscript markup: the engine gave a
# superscript to a note that already had one, and wrote the first `<` of the
# old one as `&lt;`. What follows `&lt;` is the old superscript, unbroken.
WRAPPED = re.compile(r"<sup>&</sup>lt;(sup>.*)")

# What the engine leaves of a quotation mark it wrote as `&quot;`, after the
# superscript closed in the middle of it: `&` inside, `quot;` after.
REST_OF_A_QUOTATION_MARK = "quot;"


def rewrite(text: str) -> str:
    """The page's text with each note opener written in the one shape."""
    # `or line`: a line that is not a note opener stays as it is.
    return "\n".join(_in_the_one_shape(line) or line for line in text.split("\n"))


def _in_the_one_shape(line: str) -> str | None:
    """The line written in the one shape, if it is a note opener; None if it is not."""
    wrapped = WRAPPED.fullmatch(line)
    if wrapped:
        # Put right only if what was inside is a note opener itself.
        return _in_the_one_shape("<" + wrapped.group(1))
    opener = OPENER.fullmatch(line)
    if opener is None:
        return None
    number, inside, rest = opener.groups()
    if inside == "":
        # The text may or may not have a space before it; it gets one.
        rest = rest.lstrip(" \t")
    elif inside in ("[", "("):
        rest = inside + rest
    elif inside == "&" and rest.startswith(REST_OF_A_QUOTATION_MARK):
        rest = '"' + rest.removeprefix(REST_OF_A_QUOTATION_MARK)
    else:
        return None
    # An opener with no text after it on its line gets no space either.
    return f"<sup>{number}</sup> {rest}" if rest else f"<sup>{number}</sup>"
