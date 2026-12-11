"""Before it converts anything, `convert` shows the settings in force and asks whether to go on.

A setting is written into every copy a run makes, and a copy is not made
again when a setting changes, so a wrong setting on a long run costs days
(the user's decision of 9 December 2026, spec SQ-47). The run starts on
Enter; `--yes` leaves the question out, for a run nobody watches; and a run
that cannot ask and has no `--yes` stops and says so.
"""

import io
import os

from tests.standins import made_up_library as made_up
from tests.standins.terminal import Keyboard
from tests.support import CommandTest


class WhatIsShownBeforeARun(CommandTest):
    def test_the_library_folder_and_the_settings_stand_under_the_list_of_files(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        shown, _, _ = report.output.partition("File 1 of 1")
        self.assertEqual(
            shown,
            "Will convert: 1 file\n"
            "  Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA]\n"
            "\n"
            f"Library folder: {self.library_folder}\n"
            "Settings for this run:\n"
            "  reading_mode          forced OCR on\n"
            "  mathematics_reading   off\n"
            "  keep_pictures         off\n"
            "  page_batch_size       100\n"
            "  low_video_memory      off\n"
            "  margin_sides          8%\n"
            "  margin_top            0%\n"
            "  margin_bottom         0%\n"
            "\n",
        )

    def test_they_are_the_settings_of_the_settings_file(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            reading_mode="balanced mode",
            mathematics_reading="on",
            keep_pictures="on",
            page_batch_size=40,
            low_video_memory="on",
            margin_sides=5,
            margin_top=3,
            margin_bottom=10,
        )

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertIn(
            "Settings for this run:\n"
            "  reading_mode          balanced mode\n"
            "  mathematics_reading   on\n"
            "  keep_pictures         on\n"
            "  page_batch_size       40\n"
            "  low_video_memory      on\n"
            "  margin_sides          5%\n"
            "  margin_top            3%\n"
            "  margin_bottom         10%\n",
            report.output,
        )

    def test_what_is_shown_is_what_the_copy_then_says_it_was_made_with(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            reading_mode="balanced mode",
            mathematics_reading="on",
            page_batch_size=40,
            low_video_memory="on",
            margin_sides=5,
            margin_top=3,
            margin_bottom=10,
        )

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--keep-pictures", "on")

        _, _, rows = report.output.partition("Settings for this run:\n")
        rows, _, _ = rows.partition("\n\n")
        shown = {}
        for row in rows.splitlines():
            name, value = row.split(maxsplit=1)
            # A margin is shown with its percent sign; a header holds the plain number.
            shown[name] = value.removesuffix(" (this run only)").removesuffix("%")
        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(len(shown), 8)
        for name, value in shown.items():
            # A header says in a sentence more what balanced mode is.
            in_the_header, _, _ = str(header[name]).partition(". ")
            self.assertEqual(in_the_header, value, name)

    def test_a_value_given_for_this_run_alone_stands_in_the_settings_place(self):
        report = self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            "--mathematics-reading",
            "on",
            "--keep-pictures",
            "on",
        )

        self.assertIn(
            "  reading_mode          forced OCR on\n"
            "  mathematics_reading   on (this run only)\n"
            "  keep_pictures         on (this run only)\n"
            "  page_batch_size       100\n",
            report.output,
        )
        # And the copy is made with what was shown.
        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["mathematics_reading"], "on")
        self.assertEqual(header["keep_pictures"], "on")

    def test_a_run_of_e_books_only_shows_the_one_setting_that_holds_for_them(self):
        # The other four say how a PDF is read; an EPUB's header has none of them.
        # The handbook's two PDFs get their copies; its e-book, which is not
        # one, fails, and is the one file left to try again.
        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY, "--retry-failures")

        self.assertIn(
            f"Library folder: {self.library_folder}\n"
            "Settings for this run:\n"
            "  keep_pictures   off\n"
            "\n",
            report.output,
        )

    def test_nothing_of_it_is_shown_when_there_is_nothing_to_convert(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertNotIn("Settings for this run", report.output)
        self.assertTrue(report.output.startswith("1 already converted.\n"))


class TheQuestionBeforeARun(CommandTest):
    def test_the_run_starts_on_enter(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, typed="\n")

        asked, _, done = report.output.partition("File 1 of 1")
        # A part of its own, under the settings. Enter means yes: "[Y/n]".
        self.assertTrue(
            asked.endswith("  margin_bottom         0%\n\nGo on? [Y/n] \n\n"),
            asked,
        )
        self.assertIn("1 converted.\n", done)
        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)

    def test_yes_in_any_letters_starts_it_too(self):
        for answer in ("y\n", "Y\n", "yes\n", " Yes \n"):
            with self.subTest(typed=answer):
                self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--redo", typed=answer)

                self.assertEqual(len(self.engine.asked), 1)
                self.engine.asked.clear()

    def test_an_answer_of_no_stops_it_with_nothing_converted_and_nothing_changed(self):
        before = self.mdcopy("status").output
        for answer in ("n\n", "no\n", "NO\n"):
            with self.subTest(typed=answer):
                report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, typed=answer)

                # Then what `mdcopy settings` shows, for a setting to be
                # changed before the next try (the user, 11 December 2026).
                self.assertTrue(
                    report.output.endswith(
                        f"Go on? [Y/n] {answer}Nothing was converted.\n\n"
                        + self.mdcopy("settings").output
                    ),
                    report.output,
                )
                self.assertEqual(report.errors, "")
                self.assertEqual(report.exit_code, 0)
                self.assertEqual(self.engine.asked, [])
                self.assertEqual(self.copies(), [])
                # The tool has no note of the file as chosen and not converted.
                self.assertEqual(self.mdcopy("status").output, before)

    def test_an_answer_that_is_neither_yes_nor_no_is_asked_again(self):
        # Nothing is started on a guess (the user, 11 December 2026).
        report = self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            typed="mdcopy settings keep_pictures on\nn\n",
        )

        self.assertIn(
            "Go on? [Y/n] mdcopy settings keep_pictures on\n"
            "Answer y or n.\n"
            "Go on? [Y/n] n\n"
            "Nothing was converted.\n",
            report.output,
        )
        self.assertEqual(self.copies(), [])

    def test_asked_again_enter_still_means_yes(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, typed="maybe\n\n")

        self.assertIn("Answer y or n.\nGo on? [Y/n] \n", report.output)
        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)

    def test_a_window_closed_at_the_question_is_no_yes(self):
        # Nothing typed, not even Enter: reading the keyboard finds its end.
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, typed="")

        self.assertTrue(
            report.output.endswith("Go on? [Y/n] \nNothing was converted.\n"), report.output
        )
        self.assertEqual(self.copies(), [])

    def test_nothing_is_asked_when_there_is_nothing_to_convert(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        # At a keyboard, with nothing typed: a question would be answered no.
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, typed="")

        self.assertEqual(report.output.count("Go on?"), 0)
        self.assertTrue(report.output.startswith("1 already converted.\n"))
        self.assertEqual(report.exit_code, 0)

    def test_a_run_of_e_books_only_is_asked_too(self):
        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        report = self.mdcopy(
            "convert", made_up.PILOT_CITATION_KEY, "--retry-failures", typed="n\n"
        )

        self.assertIn("Go on? [Y/n] n\nNothing was converted.\n\nSettings file: ", report.output)


class YesGivenBeforehand(CommandTest):
    def test_with_yes_the_run_starts_without_the_question(self):
        # The test's command has no keyboard: asked, it could not answer.
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--yes")

        self.assertNotIn("Go on?", report.output)
        self.assertIn("Settings for this run:\n", report.output)
        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)

    def test_at_a_keyboard_too(self):
        report = self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            "--yes",
            stdin=Keyboard("n\n"),
            in_a_terminal_window=True,
        )

        self.assertNotIn("Go on?", report.output)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)

    def test_the_log_says_that_it_was_given(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--yes")

        first_line = self.latest_log().read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue(first_line.endswith(", and go on without the question"), first_line)

    def test_the_help_for_convert_explains_it(self):
        report = self.mdcopy("convert", "--help")

        self.assertIn("--yes ", report.output)
        self.assertIn("go on without asking", " ".join(report.output.split()))


class ARunThatCannotAsk(CommandTest):
    # No explanation: why it cannot ask is plain to whoever started it so.
    STOP = "Nothing was converted.\n  To go on: run the same command with --yes\n"

    def assert_it_stopped_before_anything_was_changed(self, report):
        self.assertEqual(report.errors, self.STOP)
        self.assertEqual(report.exit_code, 1)
        self.assertNotIn("Go on?", report.output)
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.copies(), [])
        self.assertEqual(
            self.mdcopy("status").output.count("not converted yet"), 0, "a note of the file was kept"
        )

    def test_with_no_keyboard_and_no_yes_it_stops_and_names_yes(self):
        class NeverToBeRead(io.StringIO):
            def readline(self, *args):
                raise AssertionError("the command waited for an answer nobody can give")

        report = self.mdcopy(
            "convert", made_up.ALMANAC_CITATION_KEY, yes=False, stdin=NeverToBeRead()
        )

        self.assert_it_stopped_before_anything_was_changed(report)
        # What it would have done is shown first, and the stop stands apart from it.
        self.assertTrue(
            report.output.endswith("  margin_bottom         0%\n\n"),
            report.output,
        )

    def test_at_a_keyboard_with_what_it_prints_sent_to_a_file_it_stops_too(self):
        # The question would go into the file, and the command would wait unseen.
        report = self.mdcopy(
            "convert", made_up.ALMANAC_CITATION_KEY, yes=False, stdin=Keyboard("\n")
        )

        self.assert_it_stopped_before_anything_was_changed(report)

    def test_in_a_terminal_window_with_what_is_typed_coming_from_a_file_it_stops_too(self):
        report = self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            yes=False,
            stdin=io.StringIO("\n"),
            in_a_terminal_window=True,
        )

        self.assert_it_stopped_before_anything_was_changed(report)

    def test_with_nothing_at_all_to_read_from_it_stops_too(self):
        # `mdcopy convert ... < NUL`, and what a task that Windows starts by
        # itself is given for a keyboard. On Windows, Python takes that for a
        # terminal window; the tool must not.
        with open(os.devnull, encoding="utf-8") as nothing_to_read:
            report = self.mdcopy(
                "convert",
                made_up.ALMANAC_CITATION_KEY,
                yes=False,
                stdin=nothing_to_read,
                in_a_terminal_window=True,
            )

        self.assert_it_stopped_before_anything_was_changed(report)

    def test_the_log_keeps_the_stop(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, yes=False)

        log = self.latest_log().read_text("utf-8")
        self.assertIn("Stopped: Nothing was converted.\n", log)
        self.assertIn("  To go on: run the same command with --yes\n", log)

    def test_with_nothing_to_convert_it_does_not_stop(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, yes=False)

        self.assertEqual(report.errors, "")
        self.assertEqual(report.exit_code, 0)
