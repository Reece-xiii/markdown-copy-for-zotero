"""Noise cleaning: two kinds of line noise are taken out of the engine's text, and nothing else.

A line made of `#` signs with no words goes. A dot leader, a row of dots that
runs to a page number at the end of a line, goes and the page number stays.
How many of each were removed is recorded among the copy's warnings.

Each test gives the stand-in engine one page written by hand for the fog
bells' PDF, converts it, and looks at the copy.
"""

from mdcopy.engine import PageResult
from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class NoiseCleaningTest(CommandTest):
    def convert(self, *bodies: str) -> None:
        """Convert the fog bells' PDF, whose pages the engine reads as these bodies."""
        self.engine.pages_by_pdf[made_up.FOG_PDF] = [
            PageResult(physical_page=number, body=body)
            for number, body in enumerate(bodies, start=1)
        ]
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(report.exit_code, 0, report.text)
        self.header, self.body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))

    def assert_first_page_reads(self, text: str) -> None:
        """The copy's body is one page, physical page 1, and its text is this."""
        self.assertEqual(self.body, "\n{1}\n\n" + text + "\n")


class LinesOfHashSigns(NoiseCleaningTest):
    def test_a_line_of_hash_signs_alone_is_removed(self):
        self.convert("The bell rang at dawn.\n\n##\n\nThe fog lifted.")

        self.assert_first_page_reads("The bell rang at dawn.\n\nThe fog lifted.")

    def test_a_line_of_hash_signs_followed_by_punctuation_is_removed(self):
        self.convert("The bell rang at dawn.\n\n# .\n\n###—:\n\n# ___\n\nThe fog lifted.")

        self.assert_first_page_reads("The bell rang at dawn.\n\nThe fog lifted.")

    def test_a_line_of_hash_signs_at_the_head_or_foot_of_a_page_leaves_no_empty_line(self):
        self.convert("#\n\nThe bell rang at dawn.\n\n## .", "The fog lifted.\n\n#")

        self.assertEqual(self.body, "\n{1}\n\nThe bell rang at dawn.\n\n{2}\n\nThe fog lifted.\n")

    def test_a_heading_that_has_words_is_never_touched(self):
        self.convert("# Fog Signals\n\n## 2. The bell, and the horn\n\n### ¿Qué?\n\nThe fog lifted.")

        self.assert_first_page_reads(
            "# Fog Signals\n\n## 2. The bell, and the horn\n\n### ¿Qué?\n\nThe fog lifted."
        )

    def test_a_heading_that_is_a_number_is_not_punctuation_and_stays(self):
        # The engine sometimes takes a page number for a heading. That is
        # left alone: it is not noise of the kind this step removes.
        self.convert("# 328\n\nThe fog lifted.")

        self.assert_first_page_reads("# 328\n\nThe fog lifted.")

    def test_a_hash_sign_inside_a_line_of_text_stays(self):
        self.convert("Bell # 4 rang.\n\nThe fog lifted.")

        self.assert_first_page_reads("Bell # 4 rang.\n\nThe fog lifted.")


# Three entries of a made-up contents list, each with a dot leader. A page
# that has three lines ending in a dot leader and a page number is a contents
# page, the only kind of page on which dot leaders are removed (spec SQ-37).
CONTENTS = "The bell ........ 12\nThe horn.......... 31\nThe lamp ........ 47"
CONTENTS_CLEANED = "The bell 12\nThe horn 31\nThe lamp 47"


class DotLeaders(NoiseCleaningTest):
    def test_on_a_contents_page_a_dot_leader_is_removed_and_its_page_number_kept(self):
        self.convert("Contents\n\n" + CONTENTS)

        self.assert_first_page_reads("Contents\n\n" + CONTENTS_CLEANED)

    def test_a_dot_leader_of_spaced_dots_to_a_roman_numeral_is_removed(self):
        self.convert("Preface . . . . . . ix\nForeword . . . . . . . XII\nNotes . . . . . xiv")

        self.assert_first_page_reads("Preface ix\nForeword XII\nNotes xiv")

    def test_four_dots_are_not_a_dot_leader(self):
        self.convert(CONTENTS + "\nThe fog .... 58")

        self.assert_first_page_reads(CONTENTS_CLEANED + "\nThe fog .... 58")

    def test_an_ellipsis_stays(self):
        # Even one that comes before a number at the end of a line.
        ellipses = "The bell rang . . . and rang…\nAnd the count was . . . 12\nThen... 13"
        self.convert(CONTENTS + "\n" + ellipses)

        self.assert_first_page_reads(CONTENTS_CLEANED + "\n" + ellipses)

    def test_a_row_of_dots_that_does_not_run_to_a_page_number_at_the_end_of_a_line_stays(self):
        rows = "The bell .......... rang twelve times.\nAnd then ..........\n.......... 12 bells"
        self.convert(CONTENTS + "\n" + rows)

        self.assert_first_page_reads(CONTENTS_CLEANED + "\n" + rows)

    def test_a_word_made_of_the_letters_of_roman_numerals_is_not_a_page_number(self):
        # Only a numeral written the usual way, as printed page numbers are
        # read (spec CH-42), is a page number.
        words = "So......... did\nand then ..... mix\nThe count ..... iiii\nOr ...... CD"
        self.convert(CONTENTS + "\n" + words)

        self.assert_first_page_reads(CONTENTS_CLEANED + "\n" + words)

    def test_a_line_that_is_all_dot_leader_keeps_its_page_number(self):
        self.convert("The bell, the horn and the\n........ 12\nThe lamp ........ 31\nThe fog ........ 47")

        self.assert_first_page_reads("The bell, the horn and the\n12\nThe lamp 31\nThe fog 47")

    def test_spaces_after_the_page_number_do_not_hide_the_dot_leader(self):
        self.convert("The bell ........ 12  \nThe horn ........ 31\nThe lamp ........ 47")

        self.assert_first_page_reads(CONTENTS_CLEANED)


class OnlyOnAContentsPage(NoiseCleaningTest):
    # A dot leader is removed only on a page where three lines at least end
    # in a dot leader and a page number (the user, 6 December 2026; spec SQ-37).

    def test_two_dot_leaders_on_a_page_are_not_enough(self):
        self.convert("The bell ........ 12\nThe horn ........ 31")

        self.assert_first_page_reads("The bell ........ 12\nThe horn ........ 31")

    def test_the_three_must_be_on_one_page(self):
        self.convert("The bell ........ 12\nThe horn ........ 31", "The lamp ........ 47")

        self.assertEqual(
            self.body,
            "\n{1}\n\nThe bell ........ 12\nThe horn ........ 31\n\n{2}\n\nThe lamp ........ 47\n",
        )

    def test_an_ellipsis_before_a_note_number_at_the_end_of_a_paragraph_stays(self):
        # The shape of a case in the confirmation book: the author's ellipsis
        # ends a paragraph, and the note number after it is a plain digit.
        text = (
            "All night the bell rang, and the fog would not lift, and nobody came. . . . . 20\n\n"
            "In the morning the harbour was empty."
        )
        self.convert(text)

        self.assert_first_page_reads(text)

    def test_a_figure_that_is_a_row_of_dots_stays(self):
        # The shape of a figure in the born-digital translation: a row of dots
        # on a line of its own, which is what the passage is about.
        text = (
            "Listen to this row of bells:\n\n. . . . . . . . . . . .\n\n"
            "It is always heard as six pairs of bells, two seconds apart."
        )
        self.convert(text)

        self.assert_first_page_reads(text)


class WhatWasRemovedIsRecorded(NoiseCleaningTest):
    def test_the_number_removed_of_each_kind_is_among_the_copys_warnings(self):
        # The dot leader on physical page 2 is alone on its page, and stays.
        self.convert("Contents\n\n#\n\n" + CONTENTS, "## :\n\nThe fog ........ 58\n\n#")

        self.assertEqual(
            self.header["warnings"],
            [
                "Noise cleaning removed 3 lines of # signs with no words.",
                "Noise cleaning removed 3 dot leaders and kept their page numbers.",
            ],
        )

    def test_one_line_of_hash_signs_is_counted_in_the_singular(self):
        self.convert("#\n\nThe fog lifted.")

        self.assertEqual(
            self.header["warnings"], ["Noise cleaning removed 1 line of # signs with no words."]
        )

    def test_a_kind_of_which_nothing_was_removed_is_not_named(self):
        self.convert(CONTENTS)

        self.assertEqual(
            self.header["warnings"],
            ["Noise cleaning removed 3 dot leaders and kept their page numbers."],
        )

    def test_the_index_carries_the_same_warnings(self):
        self.convert("#\n\nThe fog lifted.")

        [line] = [line for line in self.index() if line["zotero_attachment_key"] == made_up.FOG_ATTACHMENT_KEY]
        self.assertEqual(line["warnings"], self.header["warnings"])
