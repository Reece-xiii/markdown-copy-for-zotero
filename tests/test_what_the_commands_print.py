"""The forms that everything the commands print keeps to (spec SQ-46).

Things of one kind look and read the same everywhere: one form for a
question, one word for one thing, one shape for a line that says what to
do. The tests of each command hold it to its own words; these hold all the
commands to the forms they share.
"""

import re

from mdcopy.engine import EngineFailure
from tests.standins import made_up_library as made_up
from tests.support import CommandTest

COMMANDS = ("convert", "refresh", "status", "doctor", "settings")


class WhatTheCommandsPrint(CommandTest):
    def everything_printed(self) -> list[str]:
        """What a spread of commands prints, runs that go wrong and stops included, each as one text."""
        self.engine.will_raise[made_up.FOG_PDF] = EngineFailure(
            "The engine ran out of memory.\nTo free some: close other large programs"
        )
        self.engine.will_stall_on_page[made_up.BUOY_PDF] = 1
        printed = [
            self.mdcopy("status"),
            self.mdcopy("convert", "--everything", typed="y\n"),
            self.mdcopy("convert", "--everything", typed="y\n"),
            self.mdcopy("convert", "--collection", "Signals", typed="1\n\n"),
            self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY),
            self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--redo"),
            self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--redo", typed="n\n"),
            self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--redo", yes=False),
            self.mdcopy("refresh"),
            self.mdcopy("status"),
            self.a_refresh_that_finds_a_stale_copy(),
            self.mdcopy("doctor"),
            self.mdcopy("settings"),
            self.mdcopy("settings", "library_folder", str(self.library_folder)),
            self.mdcopy("settings", "reading_mode"),
            self.mdcopy("settings", "keep_pictures", "all"),
            self.mdcopy("settings", "no_such_setting"),
            self.mdcopy("convert"),
            self.mdcopy("convert", ""),
            self.mdcopy("convert", "nobody1999"),
            self.mdcopy("convert", "--collection", "Nowhere"),
            self.mdcopy("convert", "--tag", "nothing carries this"),
        ]
        self.zotero.switched_off = True
        printed += [self.mdcopy("refresh"), self.mdcopy("doctor")]
        self.write_settings(zotero_address=self.an_address_where_nothing_answers())
        printed += [self.mdcopy("refresh"), self.mdcopy("status"), self.mdcopy("doctor")]
        self.settings_file.write_text("keep_pictures = some\n", encoding="utf-8")
        printed += [self.mdcopy("status"), self.mdcopy("doctor")]
        return [report.text for report in printed]

    def a_refresh_that_finds_a_stale_copy(self):
        # Zotero keeps a checksum of a stored file; a new file has a new one.
        self.in_zotero(made_up.ALMANAC_ATTACHMENT_KEY)["md5"] = "f" * 32
        return self.mdcopy("refresh")

    def test_a_line_fits_a_window_unless_it_holds_a_path_an_address_or_a_name(self):
        # 80 characters wide, so 79 at the most. A path or a web address is
        # copied from the window as it stands, and the name of a file or of
        # a collection is as long as the user made it: those are never broken.
        may_be_longer = re.compile(r'''\\|://|\[[A-Z0-9]{8}\]|--collection "''')
        too_long = [
            line
            for text in self.everything_printed()
            for line in text.splitlines()
            if len(line) > 79 and not may_be_longer.search(line)
        ]

        self.assertEqual(too_long, [])

    def test_a_line_that_says_what_to_do_reads_to_colon_and_has_no_full_stop(self):
        to_lines = [
            line.strip()
            for text in self.everything_printed()
            for line in text.splitlines()
            if line.strip().startswith("To ")
        ]

        # Enough of them for the test to mean something.
        self.assertGreater(len(set(to_lines)), 15, to_lines)
        for line in to_lines:
            self.assertRegex(line, r"^To [a-z][^:]*: \S", line)
            self.assertFalse(line.endswith("."), line)

    def test_a_line_that_says_what_to_do_never_stands_at_the_margin(self):
        # It stands two spaces in from the line it belongs to, in a report
        # as under a stop (the user, 9 December 2026).
        printed = self.everything_printed()
        printed += [self.mdcopy().text, self.mdcopy("status", "--no-such-option").text]

        # Nothing else on screen begins "To": only a line that says what to do.
        at_the_margin = [
            line for text in printed for line in text.splitlines() if line.startswith("To ")
        ]
        self.assertEqual(at_the_margin, [])

    def test_what_to_do_about_a_failure_stands_two_spaces_in_from_what_went_wrong(self):
        self.engine.will_raise[made_up.FOG_PDF] = EngineFailure(
            "The engine ran out of memory.\nTo free some: close other large programs"
        )

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        status = self.mdcopy("status")

        for output in (report.output, status.output):
            self.assertIn(
                "    The engine ran out of memory.\n"
                "      To free some: close other large programs\n",
                output,
            )

    def test_nothing_tells_the_user_what_to_do_in_any_other_shape(self):
        # The words such a line began with before there was one shape for it.
        other_shapes = r"^\s*(Run |Set it|Choose another|Open |Check |Close |Give |Correct |Switch )"
        for text in self.everything_printed():
            for line in text.splitlines():
                self.assertNotRegex(line, other_shapes)

    def test_a_file_is_in_zotero_and_a_copy_is_its_markdown_and_nothing_is_an_attachment(self):
        printed = self.everything_printed()
        printed += [self.mdcopy("--help").text]
        printed += [self.mdcopy(command, "--help").text for command in COMMANDS]

        for text in printed:
            self.assertNotIn("attachment", text.lower())

    def test_a_copy_is_called_a_markdown_copy_wherever_it_is_printed(self):
        # In full, so that nobody takes it for a copy of the PDF (the user,
        # 10 December 2026). Left alone on purpose, and not on a screen: the
        # log's first line, the warnings in a copy's header, the folder README.
        printed = self.everything_printed()
        printed += [self.mdcopy().text, self.mdcopy("--help").text]
        printed += [self.mdcopy(command, "--help").text for command in COMMANDS]
        printed += [self.mdcopy("settings", name).text for name in ("library_folder", "keep_pictures")]

        for text in printed:
            # As one line: a `--help` text may break between the two words.
            as_one_line = " ".join(text.split())
            self.assertNotRegex(as_one_line, r"(?i)(?<!Markdown )\bcop(y|ies)\b")

    def test_it_is_the_engine_everywhere(self):
        printed = self.everything_printed()
        printed += [self.mdcopy(command, "--help").text for command in COMMANDS]

        for text in printed:
            self.assertNotIn("PDF engine", text)

    def test_a_copy_is_named_without_its_ending_in_every_list(self):
        for text in self.everything_printed():
            for line in text.splitlines():
                if "Log: " not in line:
                    self.assertNotRegex(line, r"\]\.md\b", line)

    def test_no_count_of_nought_is_printed(self):
        for text in self.everything_printed():
            self.assertNotRegex(text, r"(?m)(: 0 (files?|Markdown cop(y|ies))$|\b0 (converted|failed|skipped|stale)\b)")

    def test_a_question_answered_yes_or_no_ends_with_the_two_letters_and_the_capital_is_enter(self):
        # Enter is typed, not printed: on the screen it ends the question's line.
        asked = self.mdcopy("convert", "--everything", typed="\n")

        self.assertTrue(asked.output.endswith("\nGo on? [y/N] \nNothing was converted.\n"))
        self.assertEqual(self.copies(), [])

        # Where Enter means yes, the capital is the Y.
        asked = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, typed="n\n")

        self.assertTrue(asked.output.endswith("\nGo on? [Y/n] n\nNothing was converted.\n"))
        self.assertEqual(self.copies(), [])

    def test_a_question_that_asks_for_a_value_ends_with_what_enter_gives_in_brackets(self):
        asked = self.mdcopy("convert", "--collection", "Signals", typed="\n")

        self.assertTrue(
            asked.output.endswith("\nWhich one, by its number? [none] \nNothing was converted.\n")
        )

    def test_a_wait_is_announced_in_one_form(self):
        refresh = self.mdcopy("refresh")

        self.assertTrue(
            refresh.output.startswith("Reading the whole library from Zotero. About a minute.\n")
        )

    def test_the_parts_of_what_convert_prints_are_parted_by_one_empty_line(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        # The list, how the copies will be made, the run, how it ended.
        self.assertEqual(len(report.output.split("\n\n")), 4, report.output)

        asked = self.mdcopy("convert", "--collection", "Harbour", "--redo", typed="\n")

        # And the question, which is a part of its own.
        parts = asked.output.split("\n\n")
        self.assertEqual(len(parts), 5, asked.output)
        self.assertEqual(parts[2], "Go on? [Y/n] ")

        for output in (report.output, asked.output):
            self.assertNotIn("\n\n\n", output)
            self.assertFalse(output.startswith("\n"))


class ALongReason(CommandTest):
    def reason_as_reported(self, reason: str) -> list[str]:
        """The lines the final report gives a reason, when the engine fails the fog bells with it."""
        self.engine.will_raise[made_up.FOG_PDF] = EngineFailure(reason)
        # Tried again each time, so that every reason given is the one reported.
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--retry-failures")
        return [line for line in self.final_report(report).splitlines() if line.startswith("    ")]

    def test_a_long_sentence_is_broken_to_fit_the_window_even_with_a_stroke_in_it(self):
        lines = self.reason_as_reported(
            "The download ran at 2 Mbit/s and/or stopped, which is slower than the engine "
            "allows for a file of this size on this computer."
        )

        self.assertGreater(len(lines), 1)
        for line in lines:
            self.assertLessEqual(len(line), 79, line)

    def test_a_line_that_holds_a_path_or_a_web_address_is_never_broken(self):
        for whole in (
            r"The engine could not open C:\Users\someone\Zotero\storage\ABCD1234\A very long file name indeed, of a book.pdf",
            "The engine could not open /home/someone/Zotero/storage/ABCD1234/A very long file name indeed, of a book.pdf",
            "The engine asked https://models.example.org/a/very/long/address/for/its/files and was told no, twice over",
        ):
            with self.subTest(whole=whole):
                self.assertEqual(self.reason_as_reported(whole), ["    " + whole])

    def test_an_empty_line_inside_a_reason_carries_no_spaces(self):
        report_lines = self.reason_as_reported("The first part.\n\nThe second part.")

        self.assertEqual(report_lines, ["    The first part.", "    The second part."])


class WhatFollowsWhat(CommandTest):
    def test_a_stop_stands_apart_from_what_refresh_printed_before_it(self):
        self.zotero.switched_off = True

        report = self.mdcopy("refresh")

        self.assertEqual(
            report.output, "Reading the whole library from Zotero. About a minute.\n\n"
        )
        self.assertTrue(report.errors.startswith("Zotero's local service is switched off.\n"))

    def test_status_says_how_to_try_failed_and_skipped_files_again(self):
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure("The engine could not open the file.")
        self.mdcopy("convert", "--collection", "Harbour")

        report = self.mdcopy("status")

        self.assertIn(
            "Failed: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    The engine could not open the file.\n"
            "  To try one again: mdcopy convert <citation-key> --retry-failures\n",
            report.output,
        )

    def test_status_does_not_say_it_where_nothing_failed_in_the_engine(self):
        self.mdcopy("convert", made_up.HERON_CITATION_KEY)  # its file has been moved away

        self.assertNotIn("--retry-failures", self.mdcopy("status").output)

    def test_a_value_a_setting_cannot_have_is_refused_in_two_short_lines(self):
        report = self.mdcopy("settings", "reading_mode", "read from the image, every page of it")

        self.assertEqual(
            report.errors,
            'The setting reading_mode cannot be "read from the image, every page of it".\n'
            "  It can be: forced OCR on, balanced mode.\n",
        )
