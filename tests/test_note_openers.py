"""Note openers: every note opener the engine marked as a superscript comes out in one shape.

The shape is `<sup>1</sup>`, a space, then the note's text. The engine breaks
some openers in fixed ways, pulling a full stop, a bracket, a quotation mark
or escaped markup into the superscript; each comes out in the same shape,
with no word changed. A plain numbered line, and the note references in the
running text, are left as they are, and nothing is linked.

Each test gives the stand-in engine one page written by hand for the fog
bells' PDF, converts it, and looks at the copy's text.
"""

from mdcopy.engine import PageResult
from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class NoteOpenersTest(CommandTest):
    def assert_comes_out_as(self, engine_text: str, copy_text: str) -> None:
        """A page the engine reads as `engine_text` stands in the copy as `copy_text`."""
        self.engine.pages_by_pdf[made_up.FOG_PDF] = [PageResult(physical_page=1, body=engine_text)]
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(report.exit_code, 0, report.text)
        _, body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        self.assertEqual(body, "\n{1}\n\n" + copy_text + "\n")


class TheOneShape(NoteOpenersTest):
    def test_an_opener_with_no_space_before_the_text_gets_one(self):
        self.assert_comes_out_as(
            "The fog lifted.\n\n<sup>9</sup>Harbour records, 1911.",
            "The fog lifted.\n\n<sup>9</sup> Harbour records, 1911.",
        )

    def test_an_opener_with_no_text_after_it_gets_no_space(self):
        self.assert_comes_out_as(
            "<sup>9.</sup>\n\nHarbour records, 1911.", "<sup>9</sup>\n\nHarbour records, 1911."
        )

    def test_an_opener_in_the_shape_already_is_left_as_it_is(self):
        self.assert_comes_out_as(
            "<sup>9</sup> Harbour records, 1911.", "<sup>9</sup> Harbour records, 1911."
        )


class TheBrokenShapes(NoteOpenersTest):
    def test_a_full_stop_inside_the_superscript(self):
        self.assert_comes_out_as(
            "<sup>1.</sup> A. Marlowe, Fog Signals (Port Ellen, 1911).\n\n<sup>12.</sup>Ibid., p. 4.",
            "<sup>1</sup> A. Marlowe, Fog Signals (Port Ellen, 1911).\n\n<sup>12</sup> Ibid., p. 4.",
        )

    def test_a_bracket_pulled_into_the_superscript(self):
        # The bracket goes back to the start of the note's text.
        self.assert_comes_out_as(
            "<sup>2. [</sup>Ada] Marlowe, Fog Signals.\n\n<sup>3(</sup>See above.)",
            "<sup>2</sup> [Ada] Marlowe, Fog Signals.\n\n<sup>3</sup> (See above.)",
        )

    def test_a_quotation_mark_pulled_in_and_left_as_an_escaped_fragment(self):
        # The engine writes the mark as `&quot;` and the superscript closes
        # in the middle of it. It goes back to the start of the text as the
        # quotation mark it was.
        self.assert_comes_out_as(
            '<sup>7. &</sup>quot;Bells at Sea," Harbour News, 1911.\n\n'
            "<sup>23&</sup>quot;Fog comes in on little feet.\"",
            '<sup>7</sup> "Bells at Sea," Harbour News, 1911.\n\n'
            '<sup>23</sup> "Fog comes in on little feet."',
        )

    def test_a_superscript_wrapped_round_escaped_superscript_markup(self):
        # The engine gave a superscript to a note that already had one, and
        # wrote the first `<` of the old one as `&lt;`.
        self.assert_comes_out_as(
            "<sup>&</sup>lt;sup>1</sup>Harbour records, 1911.\n\n"
            "<sup>&</sup>lt;sup>14</sup> On the horn, see note 3.",
            "<sup>1</sup> Harbour records, 1911.\n\n<sup>14</sup> On the horn, see note 3.",
        )


class WhatIsLeftAlone(NoteOpenersTest):
    def test_a_plain_numbered_line_is_untouched(self):
        text = "1. The bell rang at dawn.\n\n12 Harbour records, 1911.\n\n- 3. The horn."
        self.assert_comes_out_as(text, text)

    def test_note_references_inside_the_running_text_are_untouched(self):
        text = (
            "The bell rang at dawn.<sup>1</sup> The fog lifted<sup>2.</sup>\n"
            "and the horn<sup>&</sup>lt;sup>3</sup> was silent."
        )
        self.assert_comes_out_as(text, text)

    def test_nothing_is_linked(self):
        # No Markdown footnote, no link to the note: the opener is a superscript number only.
        self.assert_comes_out_as(
            "The bell rang.<sup>1</sup>\n\n<sup>1.</sup>Harbour records.",
            "The bell rang.<sup>1</sup>\n\n<sup>1</sup> Harbour records.",
        )

    def test_a_superscript_at_the_start_of_a_line_that_is_no_shape_known_is_left_as_it_is(self):
        text = (
            "<sup>a</sup> A note marked with a letter.\n\n"
            "<sup>1)</sup> A note numbered with a bracket.\n\n"
            "<sup>&</sup>lt;sup>b</sup> Escaped markup round a letter.\n\n"
            "<sup>4&</sup>amp; Co., shipwrights."
        )
        self.assert_comes_out_as(text, text)
