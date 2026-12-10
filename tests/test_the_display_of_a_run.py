"""What a run shows while a file is converted.

In a terminal window, one line is rewritten in place: the file, what the
engine is doing (with its page batch), the count, and how long the engine has
gone without a step. The time keeps counting while the engine is silent, so
the user can see that the run is alive. Sent to a file or another program,
and in the log, each step is a line of its own.
"""

from tests.standins import made_up_library as made_up
from tests.standins.terminal import screen, versions_of_the_line
from tests.support import CommandTest, a_book_of


class InATerminalWindow(CommandTest):
    def setUp(self):
        super().setUp()
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(3)

    def convert(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, in_a_terminal_window=True)
        self.assertEqual(report.exit_code, 0, report.text)
        return report

    def test_one_line_shows_the_file_the_step_the_count_and_the_time_without_a_step(self):
        versions = versions_of_the_line(self.convert().output)

        # Drawn afresh at every step.
        for page in (1, 2, 3):
            self.assertIn(f"  File 1 of 1 | reading pages: {page} of 3 | no step for 0 s", versions)

    def test_the_line_is_rewritten_in_place_and_gives_way_to_what_comes_after_the_file(self):
        report = self.convert()

        shown = screen(report.output)
        file_line = shown.index(f"File 1 of 1: {self.copy_of(made_up.FOG_ATTACHMENT_KEY).stem}")
        self.assertEqual(shown[file_line + 1], "  Converted.")

    def test_the_time_without_a_step_keeps_counting_while_the_engine_is_silent(self):
        # Two minutes over each page, with no step in between.
        self.engine.minutes_per_page[made_up.FOG_PDF] = 2

        versions = versions_of_the_line(self.convert().output)

        self.assertIn("  File 1 of 1 | starting | no step for 59 s", versions)
        self.assertIn("  File 1 of 1 | reading pages: 1 of 3 | no step for 1 min 05 s", versions)
        self.assertIn("  File 1 of 1 | reading pages: 2 of 3 | no step for 1 min 59 s", versions)

    def test_the_page_batch_is_shown_with_what_the_engine_is_doing(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(250)

        versions = versions_of_the_line(self.convert().output)

        self.assertIn("  File 1 of 1 | page batch 2 of 3, reading pages: 5 of 100 | no step for 0 s", versions)

    def test_no_line_is_wider_than_the_window(self):
        # The stand-in window's width cannot be found out, so it is taken to
        # be 80 characters; a line of 80 would run on into the next.
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(101)
        self.engine.minutes_per_page[made_up.FOG_PDF] = 2

        versions = versions_of_the_line(self.convert().output)

        self.assertEqual([version for version in versions if len(version) > 79], [])
        whole = "  File 1 of 1 | page batch 1 of 2, reading pages: 99 of 100 | no step for 1 min 05 s"
        self.assertIn(whole[:79], versions)

    def test_the_log_gets_the_steps_as_lines_at_most_one_every_20_seconds(self):
        # The three pages are read in no time: the first step, which begins
        # the work, and the last, which finishes it, are lines; the one
        # between is not. The line in place was drawn at every one of them.
        report = self.convert()

        (log,) = (self.data_folder / "logs").glob("*.log")
        text = log.read_text(encoding="utf-8")
        self.assertRegex(text, r"\d\d:\d\d:\d\d    reading pages: 1 of 3\n")
        self.assertNotIn("reading pages: 2 of 3", text)
        self.assertRegex(text, r"\d\d:\d\d:\d\d    reading pages: 3 of 3\n")
        self.assertIn("  File 1 of 1 | reading pages: 2 of 3 | no step for 0 s", versions_of_the_line(report.output))
        self.assertNotIn("\r", text)
        self.assertNotIn("no step for", text)


class WhenTheFileEndsOtherwise(CommandTest):
    def test_a_file_skipped_by_the_15_minute_rule_is_skipped_as_before_and_said_on_a_line_of_its_own(self):
        self.engine.will_stall_on_page[made_up.BUOY_PDF] = 1

        report = self.mdcopy("convert", "--collection", "Harbour", in_a_terminal_window=True)

        self.assertEqual(self.engine.stopped, [(made_up.BUOY_PDF, 15)])
        self.assertIn(
            "  Skipped: the engine reported no progress for 15 minutes.",
            screen(report.errors),
        )
        # The line counted the whole time without a step, and then gave way.
        self.assertIn(
            "  File 1 of 2 | starting | no step for 14 min 59 s", versions_of_the_line(report.output)
        )
        self.assertEqual([line for line in screen(report.output) if "no step for" in line], [])

    def test_ctrl_c_leaves_the_message_on_a_clean_line(self):
        self.engine.will_raise[made_up.LOOSE_PDF] = KeyboardInterrupt()

        report = self.mdcopy("convert", "--collection", "Harbour", in_a_terminal_window=True)

        self.assertEqual(screen(report.errors), ["  Stopped."])
        self.assertIn("  File 2 of 2 | starting | no step for 0 s", versions_of_the_line(report.output))
        # The line was wiped: nothing of it is left on the screen.
        self.assertEqual([line for line in screen(report.output) if "no step for" in line], [])


class SentToAFile(CommandTest):
    # The engine may report a step every second; a file of its lines would
    # be long. A step is a line when it begins other work, finishes its work,
    # or comes 20 seconds or more after the last line.

    def test_steps_in_quick_succession_give_a_line_when_the_work_begins_and_when_it_is_finished(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(3)

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertIn("  reading pages: 1 of 3\n  reading pages: 3 of 3\n  Converted.\n", report.output)
        self.assertNotIn("\r", report.output)
        self.assertNotIn("no step for", report.output)

    def test_steps_20_seconds_or_more_apart_are_each_a_line(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(3)
        self.engine.minutes_per_page[made_up.FOG_PDF] = 1

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertIn(
            "  reading pages: 1 of 3\n  reading pages: 2 of 3\n  reading pages: 3 of 3\n  Converted.\n",
            report.output,
        )

    def test_a_new_page_batch_is_other_work_and_gives_a_line(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = a_book_of(150)

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertIn(
            "  page batch 1 of 2, reading pages: 1 of 100\n"
            "  page batch 1 of 2, reading pages: 100 of 100\n"
            "  page batch 2 of 2, reading pages: 1 of 50\n"
            "  page batch 2 of 2, reading pages: 50 of 50\n"
            "  Converted.\n",
            report.output,
        )
