"""Warnings from the engine: what the engine says about a page reaches the copy's header.

The real engine gives one kind so far: a block it labelled a running header
or footer that is too large to be one is kept in the body, and the page
result says so (spec section C, SQ-31). The tool does not word the warning;
it carries it, so the stand-in engine here gives a warning in the words the
Marker adapter uses.
"""

from mdcopy.engine import PageResult
from tests.standins import made_up_library as made_up
from tests.support import CommandTest, a_book_of

KEPT = "Text the engine labelled a running header was kept in the body on physical page 2: 142 words."


class AWarningFromTheEngine(CommandTest):
    def convert(self, pages: list[PageResult]) -> dict:
        self.engine.pages_by_pdf[made_up.FOG_PDF] = pages
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(report.exit_code, 0, report.text)
        header, _ = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        return header

    def test_the_copys_header_names_the_page(self):
        header = self.convert(
            [
                PageResult(physical_page=1, body="The fog lifted."),
                PageResult(physical_page=2, body="The bell rang.", warnings=(KEPT,)),
            ]
        )

        self.assertEqual(header["warnings"], [KEPT])

    def test_it_stands_after_runaway_repetition_and_before_noise_cleaning(self):
        header = self.convert(
            [
                PageResult(physical_page=1, body="###\n\nThe fog lifted."),
                PageResult(physical_page=2, body="The bell rang.", warnings=(KEPT,)),
                PageResult(physical_page=3, body=" ".join(["the horn"] * 10)),
            ]
        )

        self.assertEqual(
            header["warnings"],
            [
                'Runaway repetition on physical page 3: "the horn", 10 times running. '
                "All but the first were cut.",
                KEPT,
                "Noise cleaning removed 1 line of # signs with no words.",
            ],
        )


class AWarningInAPageBatchFinishedInAnEarlierRun(CommandTest):
    def test_is_still_in_the_copy(self):
        pages = a_book_of(251)
        pages[1] = PageResult(physical_page=2, body=pages[1].body, warnings=(KEPT,))
        self.engine.pages_by_pdf[made_up.FOG_PDF] = pages
        # Ctrl+C in the second batch: the first, with the warning, is kept.
        self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        del self.engine.will_raise_on_page[made_up.FOG_PDF]
        self.engine.asked.clear()

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        # The first batch, which holds page 2, was not read again.
        self.assertEqual(self.batches_asked_for(), [(101, 200), (201, 251)])
        header, _ = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        self.assertEqual(header["warnings"], [KEPT])
