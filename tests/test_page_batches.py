"""Page batches: a long PDF is sent to the engine in parts, so that memory is not exhausted.

Each test gives the stand-in engine a long book, written by hand for the fog
bells' PDF, converts it, and looks at what the engine was asked and at the
page markers in the copy.
"""

import re

from tests.standins import made_up_library as made_up
from tests.support import CommandTest, a_book_of


class ALongBook(CommandTest):
    def convert_a_book_of(self, page_count: int):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(page_count)
        return self.mdcopy("convert", made_up.FOG_CITATION_KEY)

    def test_a_book_of_more_than_100_pages_is_sent_to_the_engine_in_page_batches_of_100(self):
        self.convert_a_book_of(251)

        self.assertEqual(self.batches_asked_for(), [(1, 100), (101, 200), (201, 251)])
        for asked in self.engine.asked:
            self.assertEqual(
                list(asked.physical_pages),
                list(range(asked.physical_pages[0], asked.physical_pages[-1] + 1)),
            )

    def test_a_book_of_100_pages_is_sent_whole(self):
        self.convert_a_book_of(100)

        self.assertEqual(self.batches_asked_for(), [(1, 100)])

    def test_the_batches_are_joined_with_every_physical_marker_once_and_in_order(self):
        self.convert_a_book_of(251)

        _, body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        # The body cut at each physical marker: the page number, then the
        # page's text up to the next marker.
        parts = re.split(r"^\{(\d+)\}$", body, flags=re.MULTILINE)
        markers = [int(number) for number in parts[1::2]]
        self.assertEqual(markers, list(range(1, 252)))
        for page, text in zip(markers, parts[2::2]):
            self.assertEqual(text.strip(), f"The text of physical page {page}.")


class ABookInterruptedHalfway(CommandTest):
    def setUp(self):
        super().setUp()
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(251)
        # Ctrl+C while the engine is at page 150, in the second batch.
        self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        del self.engine.will_raise_on_page[made_up.FOG_PDF]
        self.engine.asked.clear()

    def test_the_next_run_goes_on_from_the_batch_that_was_not_finished(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.batches_asked_for(), [(101, 200), (201, 251)])
        self.assertIn("page batches finished in an earlier run: 1 of 3", report.output)

    def test_the_copy_it_makes_has_every_page_once_and_in_order(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        _, body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        parts = re.split(r"^\{(\d+)\}$", body, flags=re.MULTILINE)
        self.assertEqual([int(number) for number in parts[1::2]], list(range(1, 252)))
        for page, text in zip(parts[1::2], parts[2::2]):
            self.assertEqual(text.strip(), f"The text of physical page {page}.")

    def test_the_finished_batches_are_not_used_once_the_file_has_changed_in_zotero(self):
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"] = "fedcba9876543210fedcba9876543210"

        self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(self.batches_asked_for(), [(1, 100), (101, 200), (201, 251)])

    def test_the_finished_batches_are_not_used_once_the_batch_size_has_changed(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            page_batch_size=150,
        )

        self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(self.batches_asked_for(), [(1, 150), (151, 251)])

    def test_retried_with_another_value_for_one_run_the_book_is_read_again_from_page_1(self):
        for option, value in (("--mathematics-reading", "on"), ("--keep-pictures", "all")):
            with self.subTest(option=option):
                report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, option, value)

                self.assertEqual(report.exit_code, 0, report.text)
                self.assertEqual(self.batches_asked_for(), [(1, 100), (101, 200), (201, 251)])
                self.assertNotIn("finished in an earlier run", report.output)
                # The next value is tried on the same book, interrupted again.
                self.copy_of(made_up.FOG_ATTACHMENT_KEY).unlink()
                self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
                self.mdcopy("convert", made_up.FOG_CITATION_KEY)
                del self.engine.will_raise_on_page[made_up.FOG_PDF]
                self.engine.asked.clear()

    def test_retried_after_a_change_of_setting_the_book_is_read_again_from_page_1(self):
        for name, value in (
            ("mathematics_reading", "on"),
            ("keep_pictures", "all"),
            ("low_video_memory", "on"),
            # Ticket 18: a long book interrupted while read with forced OCR on
            # and retried in Balanced mode is read again from page 1.
            ("reading_mode", "balanced mode"),
            # Ticket 27: the margins are part of how a page is read.
            ("margin_sides", "5"),
            ("margin_top", "5"),
            ("margin_bottom", "5"),
        ):
            with self.subTest(name=name):
                self.mdcopy("settings", name, value)

                self.mdcopy("convert", made_up.FOG_CITATION_KEY)

                self.assertEqual(self.batches_asked_for(), [(1, 100), (101, 200), (201, 251)])
                # Back to the defaults, and the book interrupted again under
                # them, so that the next setting is the only one changed.
                self.write_settings(
                    library_folder=self.library_folder, zotero_address=self.zotero.address
                )
                self.copy_of(made_up.FOG_ATTACHMENT_KEY).unlink()
                self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
                self.mdcopy("convert", made_up.FOG_CITATION_KEY)
                del self.engine.will_raise_on_page[made_up.FOG_PDF]
                self.engine.asked.clear()

    def test_retried_with_the_same_values_given_again_it_goes_on_from_the_batch_not_finished(self):
        self.mdcopy("settings", "mathematics_reading", "on")
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(251)
        self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        del self.engine.will_raise_on_page[made_up.FOG_PDF]
        self.engine.asked.clear()

        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--mathematics-reading", "on")

        self.assertEqual(self.batches_asked_for(), [(101, 200), (201, 251)])

    def test_once_the_copy_is_written_its_batches_are_not_kept(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        self.engine.asked.clear()

        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        self.assertEqual(self.batches_asked_for(), [(1, 100), (101, 200), (201, 251)])


class ThePageBatchSize(CommandTest):
    def test_it_is_a_setting(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            page_batch_size=50,
        )
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(120)

        self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(
            self.batches_asked_for(),
            [(1, 50), (51, 100), (101, 120)],
        )

    def test_a_size_that_is_not_a_whole_number_of_pages_stops_the_command_and_names_the_line(self):
        for value in ("many", "0", "-5", "12.5"):
            with self.subTest(value=value):
                self.write_settings(
                    library_folder=self.library_folder,
                    zotero_address=self.zotero.address,
                    page_batch_size=value,
                )

                report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

                self.assert_stopped_with_a_plain_message(
                    report, f"Line 3: page_batch_size = {value}", "a whole number of pages"
                )
                self.assertEqual(self.engine.asked, [])


class AnEngineThatReturnsOtherPagesThanItWasAskedFor(CommandTest):
    def test_the_file_fails_and_no_copy_is_written(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(150)
        # The page after the last of each batch comes back as well, as one
        # more page marker after each rendering would give.
        self.engine.returns_also_the_next_page.add(made_up.FOG_PDF)

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(self.copies(), [])
        self.assertIn(
            "The engine gave back other pages than it was asked for", self.final_report(report)
        )
