"""The 15-minute rule: a file on which the engine makes no progress for 15 minutes is skipped.

The engine is stopped, the reason is recorded, and the run goes on with the
next file. No test waits: the stand-in engine lets time pass on a clock the
test controls (`self.clock`), and the tool reads the time from that clock.
"""

import time

from tests.standins import made_up_library as made_up
from tests.support import CommandTest, a_book_of

BUOYS = f"Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]"


class AFileOnWhichTheEngineMakesNoProgress(CommandTest):
    # "Harbour" holds two PDFs. In the order of their copies' names: the buoy
    # book, then the loose scan of the tide tables.

    def setUp(self):
        super().setUp()
        # The engine makes no progress on the buoy book, from its first page.
        self.engine.will_stall_on_page[made_up.BUOY_PDF] = 1

    def test_it_is_skipped_and_the_run_goes_on_with_the_next_file(self):
        started = time.monotonic()
        report = self.mdcopy("convert", "--collection", "Harbour")
        seconds = time.monotonic() - started

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})
        final_report = self.final_report(report)
        self.assertIn(
            f"Skipped: 1 file\n  {BUOYS}\n"
            "    The engine reported no progress for 15 minutes.\n"
            "\n"
            "1 converted, 1 skipped.\n"
            "  To try it again: run the same command with --retry-failures\n",
            final_report,
        )
        self.assertNotIn("ailed", final_report)
        self.assertNotEqual(report.exit_code, 0)
        self.assertNotIn("Traceback", report.text)
        # The test takes no real time: the 15 minutes passed on the test's clock.
        self.assertLess(seconds, 10)

    def test_the_engine_is_stopped_after_15_minutes_without_progress(self):
        self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.stopped, [(made_up.BUOY_PDF, 15)])

    def test_the_time_is_a_setting(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            minutes_before_a_skip=30,
        )

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.stopped, [(made_up.BUOY_PDF, 30)])
        self.assertIn("no progress for 30 minutes", self.final_report(report))

    def test_status_lists_it_as_skipped_with_the_reason(self):
        self.mdcopy("convert", "--collection", "Harbour")

        report = self.mdcopy("status")

        self.assertIn(
            f"Skipped: 1 file\n  {BUOYS}\n"
            "    The engine reported no progress for 15 minutes.\n",
            report.output,
        )
        self.assertNotIn("Failed", report.output)


class SkippedFilesAreRetriedOnlyOnRequest(CommandTest):
    def setUp(self):
        super().setUp()
        self.engine.will_stall_on_page[made_up.BUOY_PDF] = 1
        self.mdcopy("convert", "--collection", "Harbour")
        # Whatever held the engine up has been put right since.
        del self.engine.will_stall_on_page[made_up.BUOY_PDF]
        self.engine.asked.clear()

    def test_the_next_run_does_not_try_it_again_and_says_so(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.asked, [])
        self.assertEqual(
            report.output,
            f"Skipped in an earlier run: 1 file\n  {BUOYS}\n"
            "    The engine reported no progress for 15 minutes.\n"
            "\n"
            "1 already converted, 1 skipped.\n"
            "  To try it again: run the same command with --retry-failures\n"
            f"Log: {self.latest_log()}\n",
        )
        self.assertNotEqual(report.exit_code, 0)

    def test_asked_to_retry_failures_the_run_tries_it_again(self):
        report = self.mdcopy("convert", "--collection", "Harbour", "--retry-failures")

        self.assertEqual([asked.pdf.name for asked in self.engine.asked], [made_up.BUOY_PDF])
        self.copy_of(made_up.BUOY_ATTACHMENT_KEY)
        self.assertIn("1 converted, 1 already converted.\n", self.final_report(report))
        self.assertEqual(report.exit_code, 0, report.text)


class AFileOnWhichTheEngineIsSlowButMakesProgress(CommandTest):
    def test_it_is_not_skipped(self):
        # Ten minutes over each page: never fifteen without a step forward,
        # though the whole file takes an hour and a half.
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(9)
        self.engine.minutes_per_page[made_up.FOG_PDF] = 10

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(self.engine.stopped, [])


class TheEngineLoading(CommandTest):
    # The real engine loads its models before it reads, and fetches them
    # first of all the first time: minutes with no page read.

    def test_a_load_that_takes_longer_than_the_time_allowed_does_not_skip_the_file(self):
        self.engine.minutes_to_load = 40

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(self.engine.stopped, [])

    def test_after_a_stop_the_engine_is_loaded_again_and_the_next_file_converts(self):
        self.engine.will_stall_on_page[made_up.BUOY_PDF] = 1
        self.engine.minutes_to_load = 40

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})
        self.assertIn(f"Skipped: 1 file\n  {BUOYS}\n", self.final_report(report))
        self.assertEqual(self.engine.loads, 2)
        self.assertEqual(self.engine.stopped, [(made_up.BUOY_PDF, 15)])


class ALongBookSkippedHalfway(CommandTest):
    def test_asked_to_retry_it_goes_on_from_the_batch_that_was_not_finished(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(251)
        self.engine.will_stall_on_page[made_up.FOG_PDF] = 150
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        del self.engine.will_stall_on_page[made_up.FOG_PDF]
        self.engine.asked.clear()

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--retry-failures")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            self.batches_asked_for(),
            [(101, 200), (201, 251)],
        )


class TheMinutesBeforeASkip(CommandTest):
    def test_a_time_that_is_not_a_whole_number_of_minutes_from_5_up_stops_the_command_and_names_the_line(self):
        for value in ("soon", "0", "-1", "7.5", "4"):
            with self.subTest(value=value):
                self.write_settings(
                    library_folder=self.library_folder,
                    zotero_address=self.zotero.address,
                    minutes_before_a_skip=value,
                )

                report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

                self.assert_stopped_with_a_plain_message(
                    report,
                    f"Line 3: minutes_before_a_skip = {value}",
                    "a whole number of minutes, 5 or more",
                )
                self.assertEqual(self.engine.asked, [])


class AnEngineThatMakesNoProgressWhereItCannotBeInterrupted(CommandTest):
    def test_the_file_is_skipped_all_the_same_and_its_pages_are_not_read(self):
        # Twenty minutes over counting the buoy book's pages, deaf to being
        # stopped meanwhile: the stop comes while no page is being read.
        self.engine.minutes_to_count_pages[made_up.BUOY_PDF] = 20

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})
        self.assertIn(f"Skipped: 1 file\n  {BUOYS}\n", self.final_report(report))
        self.assertEqual([asked.pdf.name for asked in self.engine.asked], [made_up.LOOSE_PDF])
