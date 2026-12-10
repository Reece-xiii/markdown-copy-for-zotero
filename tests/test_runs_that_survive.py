"""A run of `mdcopy convert` can be left alone and interrupted, and never redoes finished work."""

from mdcopy.engine import EngineFailure, PageResult
from tests.standins import made_up_library as made_up
from tests.standins.terminal import Keyboard
from tests.support import CommandTest


class RunningTheSameSelectionAgain(CommandTest):
    def test_the_second_run_converts_nothing_and_reports_the_copies_as_up_to_date(self):
        self.mdcopy("convert", "--collection", "Harbour")
        asked_in_the_first_run = list(self.engine.asked)
        written_in_the_first_run = {copy: copy.read_bytes() for copy in self.copies()}

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.asked, asked_in_the_first_run)
        self.assertEqual(
            {copy: copy.read_bytes() for copy in self.copies()}, written_in_the_first_run
        )
        # That nothing will be converted is said once, with what to do about it.
        log = self.latest_log()
        self.assertEqual(
            report.output,
            "2 already converted.\n"
            "  To convert them again: run the same command with --redo\n"
            f"Log: {log}\n",
        )

    def test_a_run_in_which_every_copy_is_up_to_date_has_succeeded(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(report.errors, "")

    def test_only_what_has_no_copy_yet_is_converted(self):
        # "To read" holds the harbour lights, which are also in "Coast / Signals".
        self.mdcopy("convert", "--collection", "To read")

        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertIn("Will convert: 1 file\n", report.output)
        self.assertIn("Already converted: 1 file\n", report.output)
        self.assertIn("1 converted, 1 already converted.\n", self.final_report(report))
        self.assertEqual(
            [asked.pdf.name for asked in self.engine.asked], [made_up.LIGHTS_PDF, made_up.FOG_PDF]
        )

    def test_a_copy_the_user_deleted_is_converted_again(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).unlink()

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)
        self.assertIn("1 converted.\n", self.final_report(report))


class TheEngineAfterARun(CommandTest):
    def test_the_engine_is_let_go_of_when_the_run_is_over(self):
        # The real engine's process is ended, so none is left running.
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertFalse(self.engine.loaded)

    def test_and_when_a_file_failed_in_a_way_nobody_foresaw(self):
        self.engine.will_raise[made_up.LOOSE_PDF] = RuntimeError("a fault in the engine")

        self.mdcopy("convert", "--collection", "Harbour")

        self.assertFalse(self.engine.loaded)


class TheFinalReport(CommandTest):
    def test_it_counts_in_one_sentence_and_leaves_out_what_is_nought(self):
        report = self.mdcopy("convert", "--collection", "To read")

        self.assertTrue(self.final_report(report).startswith("1 converted.\n"))
        for nought in ("up to date", "failed", "skipped", " 0 "):
            self.assertNotIn(nought, self.final_report(report))

    def test_where_the_copies_are_is_said_before_the_run_and_not_again(self):
        report = self.mdcopy("convert", "--collection", "To read")

        self.assertEqual(report.output.count(f"Library folder: {self.library_folder}\n"), 1)
        self.assertNotIn("Library folder", self.final_report(report))

    def test_no_line_is_longer_than_a_window_unless_it_holds_a_name_or_a_path(self):
        self.engine.will_raise[made_up.BUOY_PDF] = RuntimeError("out of cheese " * 12)
        report = self.mdcopy("convert", "--collection", "Harbour")

        for line in report.text.splitlines():
            if "[" not in line and "\\" not in line and "/" not in line:
                self.assertLessEqual(len(line), 79, line)


class AFileThatFails(CommandTest):
    # "Harbour" holds two PDFs. In the order of their copies' names: the buoy
    # book, then the loose scan of the tide tables.

    def setUp(self):
        super().setUp()
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure(
            "The engine could not open the file."
        )

    def test_it_does_not_stop_the_run(self):
        self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})

    def test_the_final_report_names_it_with_its_reason(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        final_report = self.final_report(report)
        self.assertIn(
            "Failed: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    The engine could not open the file.\n"
            "\n"
            "1 converted, 1 failed.\n"
            "  To try it again: run the same command with --retry-failures\n",
            final_report,
        )
        self.assertNotEqual(report.exit_code, 0)
        self.assertNotIn("Traceback", report.text)

    def test_it_has_no_copy_and_no_line_in_the_index(self):
        self.mdcopy("convert", "--collection", "Harbour")

        self.assertNotIn(made_up.BUOY_ATTACHMENT_KEY, self.attachments_copied())
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )

    def test_an_engine_that_breaks_in_a_way_nobody_foresaw_does_not_stop_the_run_either(self):
        self.engine.will_raise[made_up.BUOY_PDF] = RuntimeError("out of cheese")

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})
        self.assertIn(
            "Failed: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    Something went wrong that the tool did not foresee.\n"
            "    RuntimeError: out of cheese\n"
            "    The log of this run has the details.\n",
            report.output,
        )
        self.assertIn(
            "  Failed: something went wrong that the tool did not foresee.\n", report.errors
        )
        self.assertNotIn("Traceback", report.text)


class FailedFilesAreRetriedOnlyOnRequest(CommandTest):
    def setUp(self):
        super().setUp()
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure(
            "The engine could not open the file."
        )
        self.mdcopy("convert", "--collection", "Harbour")
        # Whatever was wrong has been put right since.
        del self.engine.will_raise[made_up.BUOY_PDF]
        self.engine.asked.clear()

    def test_the_next_run_does_not_try_the_failed_file_again(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.asked, [])
        self.assertNotIn(made_up.BUOY_ATTACHMENT_KEY, self.attachments_copied())
        self.assertNotEqual(report.exit_code, 0)

    def test_the_next_run_still_reports_it_as_failed_with_its_reason_and_says_how_to_retry(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        # Said once: nothing stands above it, since nothing will be converted.
        log = self.latest_log()
        self.assertEqual(
            report.output,
            "Failed in an earlier run: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    The engine could not open the file.\n"
            "\n"
            "1 already converted, 1 failed.\n"
            "  To try it again: run the same command with --retry-failures\n"
            f"Log: {log}\n",
        )

    def test_asked_to_retry_failures_the_run_tries_it_again(self):
        report = self.mdcopy("convert", "--collection", "Harbour", "--retry-failures")

        self.assertEqual([asked.pdf.name for asked in self.engine.asked], [made_up.BUOY_PDF])
        self.copy_of(made_up.BUOY_ATTACHMENT_KEY)
        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("1 converted, 1 already converted.\n", self.final_report(report))

    def test_once_it_has_its_copy_it_is_up_to_date_like_any_other(self):
        self.mdcopy("convert", "--collection", "Harbour", "--retry-failures")

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("2 already converted.\n", report.output)

    def test_a_retry_that_fails_again_is_reported_with_its_new_reason(self):
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure("The engine ran out of memory.")

        report = self.mdcopy("convert", "--collection", "Harbour", "--retry-failures")

        self.assertIn("    The engine ran out of memory.\n", report.output)
        self.assertNotIn("could not open the file", report.output)

    def test_a_file_that_failed_in_one_selection_is_not_tried_again_in_another(self):
        # The buoy book is also what "Harbour / Signals" holds.
        report = self.mdcopy("convert", "--collection", "Harbour / Signals")

        self.assertEqual(self.engine.asked, [])
        self.assertIn(
            "Failed in an earlier run: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    The engine could not open the file.\n",
            report.output,
        )

    def test_it_is_still_not_tried_again_after_its_file_was_away_for_a_run(self):
        # A file that is not where Zotero says is looked at afresh every run.
        # That must not wipe out what is known of the engine's failure.
        file = self.zotero_files[made_up.BUOY_ATTACHMENT_KEY]
        away = file.with_name("moved away.pdf")
        file.rename(away)
        self.mdcopy("convert", "--collection", "Harbour")
        away.rename(file)

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.asked, [])
        self.assertIn(
            "Failed in an earlier run: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    The engine could not open the file.\n",
            report.output,
        )

    def test_the_help_for_convert_names_the_option(self):
        report = self.mdcopy("convert", "--help")

        self.assertIn("--retry-failures", report.output)


class AFileTheToolCanSeeItCannotConvert(CommandTest):
    # The heron book's PDF is a linked file that has been moved away. Seeing
    # that costs nothing, so every run looks afresh.

    def test_it_is_in_the_final_report_as_a_file_that_cannot_be_converted_with_its_reason(self):
        report = self.mdcopy("convert", made_up.HERON_CITATION_KEY)

        final_report = self.final_report(report)
        self.assertIn("Cannot be converted: 1 file", final_report)
        self.assertIn(f"[{made_up.HERON_ATTACHMENT_KEY}]", final_report)
        self.assertIn("The file is not where Zotero says it is", final_report)
        self.assertNotIn("--retry-failures", final_report)

    def test_status_calls_it_by_the_same_words(self):
        self.mdcopy("convert", made_up.HERON_CITATION_KEY)

        report = self.mdcopy("status")

        self.assertIn(
            "Cannot be converted: 1 file\n"
            f"  Quill - 2011 - Herons of the Estuary [{made_up.HERON_ATTACHMENT_KEY}]\n"
            "    The file is not where Zotero says it is:\n"
            f"    {self.zotero_files[made_up.HERON_ATTACHMENT_KEY]}\n",
            report.output,
        )
        self.assertNotIn("Failed", report.output)

    def test_once_the_file_is_back_the_next_run_converts_it_without_being_asked_to_retry(self):
        self.mdcopy("convert", made_up.HERON_CITATION_KEY)
        file = self.zotero_files[made_up.HERON_ATTACHMENT_KEY]
        file.parent.mkdir(parents=True)
        file.write_bytes(b"%PDF-1.4")
        self.engine.pages_by_pdf[made_up.HERON_PDF] = [
            PageResult(physical_page=1, body="Herons stand where the tide turns.")
        ]

        report = self.mdcopy("convert", made_up.HERON_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.HERON_ATTACHMENT_KEY)

    def test_an_epub_that_cannot_be_read_is_in_the_final_report_as_failed_with_its_reason(self):
        # The made-up library's EPUB is a line of text, not an EPUB.
        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assertIn(
            "Failed: 1 file\n"
            f"  Nettle - 1999 - The Pilot's Handbook [{made_up.PILOT_EPUB_KEY}]\n"
            "    The file is not an EPUB.\n"
            "\n"
            "2 converted, 1 failed.\n",
            self.final_report(report),
        )
        # While the run goes, only what went wrong, in a line.
        self.assertIn("  Failed: the file is not an EPUB.\n", report.errors)
        self.assertNotIn("ZIP", report.errors)


class AnInterruptedRun(CommandTest):
    # "Harbour" holds two PDFs. The user presses Ctrl+C while the second, the
    # loose scan of the tide tables, is being read.

    def setUp(self):
        super().setUp()
        self.engine.will_raise[made_up.LOOSE_PDF] = KeyboardInterrupt()
        self.interrupted = self.mdcopy("convert", "--collection", "Harbour")
        del self.engine.will_raise[made_up.LOOSE_PDF]
        self.engine.asked.clear()

    def test_the_command_says_that_it_was_stopped_and_how_to_go_on(self):
        # One word for it, under the file and in the last lines.
        self.assertEqual(self.interrupted.errors, "  Stopped.\n")
        self.assertTrue(
            self.final_report(self.interrupted).startswith(
                "Stopped: 1 converted, 1 not reached.\n"
                "  To convert the rest: run the same command again\n"
            ),
            self.interrupted.output,
        )
        self.assertNotIn("nterrupt", self.interrupted.text)
        self.assertNotEqual(self.interrupted.exit_code, 0)
        self.assertNotIn("Traceback", self.interrupted.text)

    def test_the_engine_is_let_go_of(self):
        # The real engine's process is ended, so none is left running.
        self.assertFalse(self.engine.loaded)

    def test_the_file_finished_before_the_interruption_stays_finished(self):
        _, body = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        self.assertIn("Red to port on the way in.", body)

    def test_it_leaves_no_half_written_copy_and_no_index_line_without_a_file(self):
        self.assertEqual(self.attachments_copied(), {made_up.BUOY_ATTACHMENT_KEY})
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assert_the_library_folder_holds_only_what_belongs_there()

    def test_starting_again_finishes_the_rest_and_redoes_nothing(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual([asked.pdf.name for asked in self.engine.asked], [made_up.LOOSE_PDF])
        self.assertEqual(
            self.attachments_copied(), {made_up.BUOY_ATTACHMENT_KEY, made_up.LOOSE_ATTACHMENT_KEY}
        )
        self.assertIn("1 converted, 1 already converted.\n", self.final_report(report))
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )


class ACopyIsWrittenWholeOrNotAtAll(CommandTest):
    def test_a_copy_that_cannot_be_written_to_its_end_is_not_there_at_all(self):
        # Half of a character that has lost its other half cannot be written
        # to a file as text. Python finds that out in the middle of writing.
        self.engine.pages_by_pdf[made_up.BUOY_PDF] = [
            PageResult(physical_page=1, body="Red to port \ud83d on the way in.")
        ]

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assert_the_library_folder_holds_only_what_belongs_there()
        self.assertIn("Failed: 1 file", report.output)
        self.assertNotIn("Traceback", report.text)

    def test_what_a_run_that_was_killed_while_writing_left_behind_is_cleared_away(self):
        # A run stopped by a power cut cannot tidy up after itself. What it
        # was writing is left under a name of its own, never under a copy's.
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        left_behind = self.library_folder / "_unfinished.tmp"
        left_behind.write_text("---\ntitle: half a co", encoding="utf-8")

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertFalse(left_behind.exists())
        self.assert_the_library_folder_holds_only_what_belongs_there()


class TextThatCannotBeWrittenAsItStands(CommandTest):
    # Text saved from the web can hold half of a character that has lost its
    # other half (written here as \ud83d). Files, the log and the catalogue
    # all refuse such text unless the tool sees to it.

    def test_a_title_that_holds_half_a_character_does_not_stop_the_run(self):
        self.in_zotero(made_up.BUOY_ITEM_KEY)["title"] = "Buoys \ud83d and Marks"

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            self.copy_of(made_up.BUOY_ATTACHMENT_KEY).name,
            "Sedge - 2016 - Buoys and Marks [PDF1BUOY].md",
        )
        header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        self.assertEqual(header["title"], "Buoys \ud83d and Marks")

    def test_a_reason_that_holds_half_a_character_does_not_stop_the_run(self):
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure("The engine choked on \ud83d.")

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})
        self.assertIn("Failed: 1 file", report.output)
        self.assertIn("The engine choked on", self.mdcopy("status").output)


class WhileARunIsGoing(CommandTest):
    # "Coast / Signals" holds the fog bells, of one page, and the harbour
    # lights, of two.

    def test_it_shows_which_file_is_being_converted_and_how_many_there_are(self):
        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        first = f"File 1 of 2: {self.copy_of(made_up.FOG_ATTACHMENT_KEY).stem}\n"
        second = f"File 2 of 2: {self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY).stem}\n"
        self.assertIn(first, report.output)
        self.assertIn(second, report.output)
        self.assertLess(report.output.index(first), report.output.index(second))

    def test_it_shows_how_far_the_file_in_hand_has_got_as_the_engine_reports_it(self):
        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        _, _, about_the_second = report.output.partition("File 2 of 2")
        self.assertIn("  reading pages: 1 of 2\n  reading pages: 2 of 2\n  Converted.\n", about_the_second)

    def test_a_file_that_fails_is_named_as_failed_where_it_stood_in_the_run(self):
        self.engine.will_raise[made_up.FOG_PDF] = EngineFailure("The engine ran out of memory.")

        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertIn("  Failed: the engine ran out of memory.\n", report.errors)
        self.assertIn("File 2 of 2: ", report.output)


class TheLogOfARun(CommandTest):
    def logs(self) -> list[str]:
        """The text of each log in the tool data folder, oldest first."""
        files = sorted((self.data_folder / "logs").glob("*.log"), key=lambda file: file.stat().st_mtime_ns)
        return [file.read_text(encoding="utf-8") for file in files]

    def test_each_run_writes_a_log_of_its_own_in_the_tool_data_folder(self):
        self.mdcopy("convert", "--collection", "Harbour")
        self.mdcopy("convert", "--collection", "Harbour")

        first, second = self.logs()
        self.assertIn("2 converted.", first)
        self.assertIn("2 already converted.", second)
        self.assert_the_library_folder_holds_only_what_belongs_there()

    def test_the_log_says_what_was_chosen_and_how_each_file_ended_with_the_time(self):
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure("The engine ran out of memory.")

        self.mdcopy("convert", "--collection", "Harbour")

        (log,) = self.logs()
        self.assertIn('convert, collection "Harbour"', log)
        self.assertIn("File 1 of 2: Sedge - 2016 - Buoys and Marks", log)
        self.assertIn("Failed: the engine ran out of memory.", log)
        self.assertIn("File 2 of 2: Unknown - n.d. - Tide Tables", log)
        self.assertIn("  Converted.", log)
        # Every line begins with the time of day, as 21:05:33.
        for line in log.splitlines():
            self.assertRegex(line, r"^\d\d:\d\d:\d\d  ")

    def test_the_log_keeps_the_details_of_a_failure_nobody_foresaw(self):
        self.engine.will_raise[made_up.BUOY_PDF] = RuntimeError("out of cheese")

        report = self.mdcopy("convert", "--collection", "Harbour")

        (log,) = self.logs()
        self.assertIn("Traceback", log)
        self.assertIn("RuntimeError: out of cheese", log)
        self.assertIn("The log of this run has the details.", report.text)

    def test_the_final_report_says_where_the_log_is(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        (log_file,) = (self.data_folder / "logs").glob("*.log")
        self.assertTrue(report.output.endswith(f"\nLog: {log_file}\n"), report.output)

    def test_the_log_of_a_run_stopped_with_ctrl_c_says_that_it_was_stopped(self):
        self.engine.will_raise[made_up.LOOSE_PDF] = KeyboardInterrupt()

        self.mdcopy("convert", "--collection", "Harbour")

        (log,) = self.logs()
        self.assertIn("  Stopped.", log)
        self.assertIn("Stopped: 1 converted, 1 not reached.", log)

    def test_a_run_that_could_not_start_is_logged_with_the_reason(self):
        self.zotero.switched_off = True

        self.mdcopy("convert", "--collection", "Harbour")

        (log,) = self.logs()
        self.assertIn("Stopped: Zotero's local service is switched off.", log)

    def test_status_writes_no_log(self):
        self.mdcopy("status")

        self.assertFalse((self.data_folder / "logs").exists())


class InterruptedBeforeTheRunBegan(CommandTest):
    def test_ctrl_c_at_a_question_ends_the_command_with_a_plain_word(self):
        # A stand-in for the keyboard, made here because only this test needs
        # it: asked for a line, it does what Python does when Ctrl+C is pressed.
        class CtrlCAtTheKeyboard(Keyboard):
            def readline(self, *args):
                raise KeyboardInterrupt

        report = self.mdcopy(
            "convert",
            "--everything",
            stdin=CtrlCAtTheKeyboard(""),
            in_a_terminal_window=True,
            yes=False,
        )

        self.assertTrue(report.output.endswith("Go on? [y/N] "), report.output)

        self.assertEqual(report.errors, "\nStopped.\n")
        self.assertNotEqual(report.exit_code, 0)
        self.assertEqual(self.copies(), [])


class ALibraryFolderThatCannotBeMade(CommandTest):
    def test_the_run_stops_before_the_engine_has_spent_its_time_on_any_file(self):
        # A folder cannot be made inside something that is a file. A drive
        # that is not plugged in gives the same kind of refusal.
        in_the_way = self.temp / "not a folder"
        in_the_way.write_text("a file", encoding="utf-8")
        self.write_settings(
            library_folder=in_the_way / "library", zotero_address=self.zotero.address
        )

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("The library folder is not there and cannot be made.", report.errors)
        self.assertIn(str(in_the_way / "library"), report.errors)
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(self.engine.asked, [])
