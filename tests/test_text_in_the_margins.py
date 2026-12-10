"""Text in the margins: a block of text lying wholly inside a margin of a PDF page is left out of the body.

One rule for all four edges (spec section C, item 7, SQ-50): the sides, the
top and the bottom each have a distance, a setting, in percent of the page,
and 0 leaves nothing out at that edge. It comes after the engine's own
labels: running headers and footers are left out by those, as before, and
this rule is for text the labels did not catch, such as a publisher's stamp
printed down the side of every page.

The engine does the leaving out, because only it knows where a block stands.
So each test gives the stand-in engine a page as blocks of text with their
places (`PageOfBlocks`), and the stand-in leaves out what the real engine
would, by the seam's own test of a box.
"""

from mdcopy.engine import Box, EdgeLine, PageResult
from tests.standins import made_up_library as made_up
from tests.standins.engine import PageOfBlocks, TextAt
from tests.support import CommandTest

# Where the body of a made-up page stands, and a stamp printed down its right
# side, as on the article that raised this: a strip 1% of the page wide, its
# inner edge 3% from the page's edge.
BODY = Box(left=0.12, top=0.10, right=0.88, bottom=0.90)
DOWN_THE_RIGHT_SIDE = Box(left=0.97, top=0.02, right=0.98, bottom=0.96)
STAMP = "Downloaded from a made-up library on the day of the long tide."


class TextInTheMarginsTest(CommandTest):
    def convert(self, *pages: PageOfBlocks) -> None:
        """Convert the fog bells' PDF, whose pages the engine finds these blocks on."""
        self.engine.pages_by_pdf[made_up.FOG_PDF] = list(pages)
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(report.exit_code, 0, report.text)
        self.header, self.body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))


class AtTheSides(TextInTheMarginsTest):
    def test_a_stamp_down_the_side_is_left_out_of_the_body(self):
        self.convert(
            PageOfBlocks(
                1,
                (
                    TextAt("A bell is rung when the lamp cannot be seen.", BODY),
                    TextAt(STAMP, DOWN_THE_RIGHT_SIDE),
                ),
            )
        )

        self.assertEqual(self.body, "\n{1}\n\nA bell is rung when the lamp cannot be seen.\n")

    def test_the_left_side_is_a_margin_as_the_right_is(self):
        self.convert(
            PageOfBlocks(
                1,
                (
                    TextAt(STAMP, Box(left=0.02, top=0.02, right=0.04, bottom=0.96)),
                    TextAt("A bell is rung when the lamp cannot be seen.", BODY),
                ),
            )
        )

        self.assertEqual(self.body, "\n{1}\n\nA bell is rung when the lamp cannot be seen.\n")

    def test_text_that_reaches_out_of_the_margin_stays(self):
        # A note beside the text, which begins inside the outer 8% and ends
        # beyond it: wholly inside is the rule, never partly.
        beside_the_text = Box(left=0.90, top=0.30, right=0.99, bottom=0.34)
        self.convert(
            PageOfBlocks(
                1,
                (
                    TextAt("A bell is rung when the lamp cannot be seen.", BODY),
                    TextAt("See the ledger of 1841.", beside_the_text),
                ),
            )
        )

        self.assertEqual(
            self.body,
            "\n{1}\n\nA bell is rung when the lamp cannot be seen.\n\nSee the ledger of 1841.\n",
        )

    def test_the_distance_is_a_setting(self):
        # The same note lies wholly inside a side margin of 12%.
        self.mdcopy("settings", "margin_sides", "12")

        self.convert(
            PageOfBlocks(
                1,
                (
                    TextAt("A bell is rung when the lamp cannot be seen.", BODY),
                    TextAt("See the ledger of 1841.", Box(left=0.90, top=0.30, right=0.99, bottom=0.34)),
                ),
            )
        )

        self.assertEqual(self.body, "\n{1}\n\nA bell is rung when the lamp cannot be seen.\n")

    def test_at_0_nothing_is_left_out(self):
        self.mdcopy("settings", "margin_sides", "0")

        self.convert(
            PageOfBlocks(
                1,
                (
                    TextAt("A bell is rung when the lamp cannot be seen.", BODY),
                    TextAt(STAMP, DOWN_THE_RIGHT_SIDE),
                    # A mark at the very edge of the page, with no width.
                    TextAt("|", Box(left=1.0, top=0.5, right=1.0, bottom=0.6)),
                ),
            )
        )

        self.assertEqual(
            self.body,
            f"\n{{1}}\n\nA bell is rung when the lamp cannot be seen.\n\n{STAMP}\n\n|\n",
        )


# A line at the very top of a made-up page that the engine did not label a
# running header, and one at its very bottom.
AT_THE_TOP = Box(left=0.70, top=0.01, right=0.95, bottom=0.03)
AT_THE_BOTTOM = Box(left=0.30, top=0.96, right=0.70, bottom=0.98)
A_PAGE = PageOfBlocks(
    1,
    (
        TextAt("Check for updates", AT_THE_TOP),
        TextAt("A bell is rung when the lamp cannot be seen.", BODY),
        TextAt("Printed for the harbour board.", AT_THE_BOTTOM),
    ),
)


class AtTheTopAndTheBottom(TextInTheMarginsTest):
    def test_as_installed_this_rule_leaves_nothing_out_there(self):
        self.convert(A_PAGE)

        self.assertEqual(
            self.body,
            "\n{1}\n\nCheck for updates\n\nA bell is rung when the lamp cannot be seen.\n\n"
            "Printed for the harbour board.\n",
        )

    def test_the_top_has_a_distance_of_its_own(self):
        self.mdcopy("settings", "margin_top", "5")

        self.convert(A_PAGE)

        self.assertEqual(
            self.body,
            "\n{1}\n\nA bell is rung when the lamp cannot be seen.\n\nPrinted for the harbour board.\n",
        )

    def test_the_bottom_has_a_distance_of_its_own(self):
        self.mdcopy("settings", "margin_bottom", "5")

        self.convert(A_PAGE)

        self.assertEqual(
            self.body, "\n{1}\n\nCheck for updates\n\nA bell is rung when the lamp cannot be seen.\n"
        )

    def test_it_is_one_rule_for_every_edge_wholly_inside_or_not_at_all(self):
        self.mdcopy("settings", "margin_top", "5")
        self.mdcopy("settings", "margin_bottom", "5")

        self.convert(
            PageOfBlocks(
                1,
                (
                    # Each begins in a margin and ends outside it.
                    TextAt("The Fog Bells of Saltmarsh", Box(0.20, 0.03, 0.80, 0.07)),
                    TextAt("A bell is rung when the lamp cannot be seen.", BODY),
                    TextAt("The horn came later.", Box(0.12, 0.93, 0.88, 0.97)),
                ),
            )
        )

        self.assertEqual(
            self.body,
            "\n{1}\n\nThe Fog Bells of Saltmarsh\n\nA bell is rung when the lamp cannot be seen.\n\n"
            "The horn came later.\n",
        )


def a_page(physical_page: int, *in_the_margin: str) -> PageOfBlocks:
    """A page of one paragraph, with each of these texts down its right side."""
    return PageOfBlocks(
        physical_page,
        (
            TextAt(f"The text of physical page {physical_page}.", BODY),
            *(TextAt(text, DOWN_THE_RIGHT_SIDE) for text in in_the_margin),
        ),
    )


class TheCopySaysWhatWasLeftOut(TextInTheMarginsTest):
    def test_its_warnings_give_the_words_and_the_page(self):
        # The stamp has 12 words.
        self.convert(a_page(1, STAMP))

        self.assertEqual(
            self.header["warnings"],
            ["Text in the margins was left out: 12 words on physical page 1."],
        )

    def test_one_warning_counts_every_page_and_names_the_pages_in_runs(self):
        self.convert(
            a_page(1),
            a_page(2, STAMP),
            a_page(3),
            a_page(4, STAMP, "Saltmarsh Reading Room"),
            a_page(5, "1841"),
            a_page(6, STAMP),
            a_page(7),
            a_page(8, STAMP),
        )

        # 12 words, then 12 and 3, then 1, 12 and 12.
        self.assertEqual(
            self.header["warnings"],
            ["Text in the margins was left out: 52 words on physical pages 2, 4-6, 8."],
        )

    def test_one_word_is_one_word(self):
        self.convert(a_page(1, "1841"))

        self.assertEqual(
            self.header["warnings"],
            ["Text in the margins was left out: 1 word on physical page 1."],
        )

    def test_a_copy_with_nothing_left_out_has_no_such_warning(self):
        self.convert(a_page(1), a_page(2))

        self.assertEqual(self.header["warnings"], [])

    def test_it_stands_after_the_engines_own_warnings_and_before_noise_cleaning(self):
        kept = "Text the engine labelled a running header was kept in the body on physical page 2: 142 words."
        self.convert(
            a_page(1, STAMP),
            PageResult(physical_page=2, body="###\n\nThe bell rang.", warnings=(kept,)),
            PageResult(physical_page=3, body=" ".join(["the horn"] * 10)),
        )

        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 3: "the horn", 10 times running. '
                "All but the first were cut.",
                kept,
                "Text in the margins was left out: 12 words on physical page 1.",
                "Noise cleaning removed 1 line of # signs with no words.",
            ],
        )


class APageBatchFinishedInAnEarlierRun(CommandTest):
    def interrupted_in_its_second_batch(self) -> None:
        """A book of 251 pages with a stamp on page 2, stopped with Ctrl+C on page 150: its first batch is kept."""
        self.engine.pages_by_pdf[made_up.FOG_PDF] = [
            a_page(number, STAMP) if number == 2 else a_page(number) for number in range(1, 252)
        ]
        self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        del self.engine.will_raise_on_page[made_up.FOG_PDF]
        self.engine.asked.clear()

    def test_still_says_what_was_left_out_of_it(self):
        self.interrupted_in_its_second_batch()

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        # The first batch, which holds page 2, was not read again.
        self.assertEqual(self.batches_asked_for(), [(101, 200), (201, 251)])
        header, _ = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        self.assertEqual(
            header["warnings"], ["Text in the margins was left out: 12 words on physical page 2."]
        )

    # That a batch made with other margins is not used is in the tests of
    # page batches, with every other setting the engine is told.


class PrintedPageNumbers(TextInTheMarginsTest):
    def test_a_page_number_in_a_margin_is_still_read_though_its_line_is_out_of_the_body(self):
        # A number in the outer corner of each page, which the engine did not
        # label a running header: it is read as an edge line, as before, and
        # only its line no longer stands in the body.
        in_the_corner = Box(left=0.93, top=0.03, right=0.96, bottom=0.05)

        def page(physical_page: int, printed: str) -> PageOfBlocks:
            return PageOfBlocks(
                physical_page,
                (
                    TextAt(printed, in_the_corner),
                    TextAt(f"The text of physical page {physical_page}.", BODY),
                ),
                edge_lines=(EdgeLine(printed, in_the_corner, in_body=False),),
            )

        self.convert(page(1, "41"), page(2, "42"), page(3, "43"))

        self.assertEqual(
            self.body,
            "\n{1}\n\n<!-- Page: 41 -->\n\nThe text of physical page 1.\n\n"
            "{2}\n\n<!-- Page: 42 -->\n\nThe text of physical page 2.\n\n"
            "{3}\n\n<!-- Page: 43 -->\n\nThe text of physical page 3.\n",
        )
        self.assertEqual(self.header["printed_pages_read"], 3)
