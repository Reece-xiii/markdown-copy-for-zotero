"""Converting again happens only when the user asks, and a hand-edited copy is protected.

`convert` leaves a copy that is in the library folder alone. Three options
change that, each for one run: `--redo-stale` converts again the copies whose
source file has changed in Zotero, `--redo` every copy in the selection, and
`--overwrite-hand-edited` lifts the protection of a copy edited by hand.
"""

from mdcopy.engine import EngineFailure, PageResult
from tests.standins import made_up_library as made_up
from tests.standins.obsidian import as_obsidian_writes_it
from tests.support import TODAY, CommandTest

FOG_COPY = "Brine - 2001 - Fog Bells [PDF6FOGB].md"
FOG_LABEL = FOG_COPY.removesuffix(".md")

# What the engine reads in the file that took the place of the fog bells' PDF.
SECOND_EDITION = [
    PageResult(physical_page=1, body="# Fog Bells\n\nSecond edition, with the horns."),
    PageResult(physical_page=2, body="A horn carries further than a bell."),
]


class ConvertingAgainTest(CommandTest):
    # "Coast / Signals" holds two PDFs: the fog bells and the harbour lights.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Coast / Signals")
        self.fog = self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        self.engine.asked.clear()

    def replace_the_file_in_zotero(self) -> None:
        """Another file takes the place of the fog bells' PDF: Zotero's checksum of it changes."""
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"] = "f" * 32
        self.engine.pages_by_pdf[made_up.FOG_PDF] = SECOND_EDITION

    def edit_the_body_by_hand(self) -> None:
        text = self.fog.read_text(encoding="utf-8")
        self.assertIn("A bell is rung", text)
        self.fog.write_text(
            text.replace("A bell is rung", "A bell is tolled"), encoding="utf-8", newline="\n"
        )

    def the_user_edits_the_copy_while_the_engine_reads(self) -> None:
        """From now on, the fog bells' copy is edited by hand at the moment the engine reads its PDF."""
        read_pages = self.engine.read_pages

        def read_pages_while_the_user_edits(pdf, physical_pages, report, how):
            if pdf.name == made_up.FOG_PDF:
                self.edit_the_body_by_hand()
            return read_pages(pdf, physical_pages, report, how)

        # The stand-in engine's own way of reading is put behind this one.
        self.engine.read_pages = read_pages_while_the_user_edits

    def pdfs_sent_to_the_engine(self) -> list[str]:
        return [asked.pdf.name for asked in self.engine.asked]

    def header_of_the_fog_bells(self) -> dict:
        return self.header_and_body(self.fog)[0]


class AStaleCopy(ConvertingAgainTest):
    def setUp(self):
        super().setUp()
        self.replace_the_file_in_zotero()

    def test_convert_leaves_it_alone_unless_asked(self):
        as_it_was = self.fog.read_bytes()

        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [])
        self.assertEqual(self.fog.read_bytes(), as_it_was)
        self.assertIn("2 already converted.\n", report.output)

    def test_asked_to_redo_the_stale_copies_it_converts_that_one_again_and_no_other(self):
        report = self.mdcopy("convert", "--collection", "Coast / Signals", "--redo-stale")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [made_up.FOG_PDF])
        self.assertIn("Second edition, with the horns.", self.fog.read_text(encoding="utf-8"))
        self.assertIn(f"Will convert again: 1 file\n  {FOG_LABEL}\n", report.output)
        self.assertIn("1 converted, 1 already converted.\n", self.final_report(report))

    def test_the_copy_made_again_records_the_new_file_and_is_stale_no_longer(self):
        self.mdcopy("refresh")
        self.assertEqual(self.header_of_the_fog_bells()["flags"], ["stale"])

        self.mdcopy("convert", "--collection", "Coast / Signals", "--redo-stale")

        header = self.header_of_the_fog_bells()
        self.assertEqual(header["source_fingerprint"], "md5:" + "f" * 32)
        self.assertEqual(header["flags"], [])
        self.assertEqual(header["page_count"], 2)
        self.assertEqual(
            next(line for line in self.index() if line["file"] == FOG_COPY)["flags"], []
        )
        self.assertNotIn("Stale", self.mdcopy("status").output)

    def test_once_it_is_made_again_the_next_run_finds_nothing_stale(self):
        self.mdcopy("convert", "--collection", "Coast / Signals", "--redo-stale")
        self.engine.asked.clear()

        report = self.mdcopy("convert", "--collection", "Coast / Signals", "--redo-stale")

        self.assertEqual(self.pdfs_sent_to_the_engine(), [])
        self.assertIn("2 already converted.\n", report.output)

    def test_it_keeps_its_file_name_whatever_has_changed_in_zotero(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("convert", "--collection", "Coast / Signals", "--redo-stale")

        self.assertEqual(self.copy_of(made_up.FOG_ATTACHMENT_KEY).name, FOG_COPY)
        self.assertEqual(self.header_of_the_fog_bells()["title"], "Fog Bells and Fog Horns")


class RedoingEveryCopyInASelection(ConvertingAgainTest):
    def test_a_chosen_copy_that_is_up_to_date_is_converted_again(self):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = SECOND_EDITION

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [made_up.FOG_PDF])
        self.assertIn("Second edition, with the horns.", self.fog.read_text(encoding="utf-8"))
        self.assertTrue(self.final_report(report).startswith("1 converted.\n"))

    def test_every_copy_in_the_selection_is_converted_again(self):
        self.mdcopy("convert", "--collection", "Coast / Signals", "--redo")

        self.assertEqual(sorted(self.pdfs_sent_to_the_engine()), [made_up.FOG_PDF, made_up.LIGHTS_PDF])

    def test_what_has_no_copy_yet_is_simply_converted(self):
        self.fog.unlink()

        report = self.mdcopy("convert", "--collection", "Coast / Signals", "--redo")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn(f"Will convert: 1 file\n  {FOG_LABEL}\n", report.output)
        self.assertIn("Will convert again: 1 file\n", report.output)
        self.assertEqual(len(self.copies()), 2)

    def test_the_new_header_says_what_zotero_says_now(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        header = self.header_of_the_fog_bells()
        self.assertEqual(header["title"], "Fog Bells and Fog Horns")
        self.assertEqual(header["converted_on"], TODAY.isoformat())
        self.assertEqual(self.copy_of(made_up.FOG_ATTACHMENT_KEY).name, FOG_COPY)

    def test_a_field_the_user_added_to_the_header_is_kept_after_the_tools_own(self):
        as_the_tool_wrote_it = self.header_of_the_fog_bells()
        without_its_abstract = dict(as_the_tool_wrote_it)
        del without_its_abstract["abstract"]
        self.rewrite_the_header(
            made_up.FOG_ATTACHMENT_KEY,
            as_obsidian_writes_it(without_its_abstract)
            + "\nrating: 4\nrelated:\n  - \"[[Tide Tables]]\"\nabstract: my own summary",
        )
        self.in_zotero(made_up.FOG_ITEM_KEY)["abstractNote"] = "On the bells rung in fog."

        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        header = self.header_of_the_fog_bells()
        self.assertEqual(
            list(header), list(as_the_tool_wrote_it) + ["rating", "related"]
        )
        self.assertEqual(header["rating"], 4)
        self.assertEqual(header["related"], ["[[Tide Tables]]"])
        # Where the user's field has the name of one of the tool's, the tool's value wins.
        self.assertEqual(header["abstract"], "On the bells rung in fog.")
        line = next(line for line in self.index() if line["file"] == FOG_COPY)
        self.assertEqual(line["rating"], 4)

    def test_a_copy_that_cannot_be_made_again_stays_as_it_was_and_still_counts_as_converted(self):
        as_it_was = self.fog.read_bytes()
        self.engine.will_raise[made_up.FOG_PDF] = EngineFailure("The engine ran out of memory.")

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        status = self.mdcopy("status")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn(
            f"Failed: 1 file\n  {FOG_LABEL}\n    The engine ran out of memory.\n",
            self.final_report(report),
        )
        self.assertEqual(self.fog.read_bytes(), as_it_was)
        self.assertIn("Converted: 2 files\n", status.output)
        self.assertNotIn("Failed", status.output)

    def test_a_copy_whose_file_is_gone_from_where_zotero_says_stays_as_it_was(self):
        as_it_was = self.fog.read_bytes()
        self.zotero_files[made_up.FOG_ATTACHMENT_KEY].unlink()

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        status = self.mdcopy("status")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn(
            f"Cannot be converted: 1 file\n  {FOG_LABEL}\n"
            "    The file is not where Zotero says it is:\n",
            self.final_report(report),
        )
        self.assertEqual(self.fog.read_bytes(), as_it_was)
        self.assertIn("Converted: 2 files\n", status.output)
        self.assertNotIn("Cannot be converted", status.output)

    def test_the_log_says_what_was_asked(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        # The first line of a log says what the run was asked to do.
        asked = [
            log.read_text(encoding="utf-8").split("\n")[0]
            for log in (self.data_folder / "logs").glob("convert *.log")
        ]
        self.assertEqual(
            sum("citation key" in line and "and convert every Markdown copy again" in line for line in asked),
            1,
        )

    def test_the_log_names_the_other_two_options_in_the_users_words(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo-stale", "--overwrite-hand-edited")

        asked = self.latest_log().read_text(encoding="utf-8").split("\n")[0]
        # The user's words, 11 December 2026.
        self.assertIn("convert the stale Markdown copies again", asked)
        self.assertIn("overwrite hand-edited Markdown copies", asked)

    def test_the_help_for_convert_names_the_three_options(self):
        report = self.mdcopy("convert", "--help")

        for option in ("--redo-stale", "--redo", "--overwrite-hand-edited"):
            self.assertIn(option, report.output)


class ACopyEditedWhileTheRunIsGoing(ConvertingAgainTest):
    # A run can take hours. The plan is made at its start, when the copy is
    # still as the tool wrote it; the user edits it before the run gets there.

    def setUp(self):
        super().setUp()
        self.the_user_edits_the_copy_while_the_engine_reads()

    def test_it_is_not_written_over(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        self.assertEqual(self.pdfs_sent_to_the_engine(), [made_up.FOG_PDF])
        self.assertIn("A bell is tolled", self.fog.read_text(encoding="utf-8"))
        self.assertNotEqual(report.exit_code, 0)
        self.assertIn(
            f"Failed: 1 file\n  {FOG_LABEL}\n"
            "    Its Markdown copy was edited by hand during the run.\n"
            "\n",
            self.final_report(report),
        )

    def test_it_still_counts_as_converted_and_is_listed_as_hand_edited(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        status = self.mdcopy("status")

        self.assertIn("Converted: 2 files\n", status.output)
        self.assertNotIn("Failed", status.output)
        self.assertIn(
            f"Hand-edited (never written over unasked): 1 Markdown copy\n  {FOG_LABEL}\n", status.output
        )


class AHandEditedCopyIsProtected(ConvertingAgainTest):
    def setUp(self):
        super().setUp()
        self.edit_the_body_by_hand()
        self.as_the_user_left_it = self.fog.read_bytes()

    def test_convert_refuses_to_write_over_it_when_asked_to_redo_the_selection(self):
        report = self.mdcopy("convert", "--collection", "Coast / Signals", "--redo")

        self.assertEqual(self.fog.read_bytes(), self.as_the_user_left_it)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [made_up.LIGHTS_PDF])
        self.assertNotEqual(report.exit_code, 0)
        # Counted before the run; named once, with what to do, after it.
        before, _, _ = report.output.partition("File 1 of 1")
        self.assertIn("Hand-edited, not written over: 1 Markdown copy\n", before)
        self.assertNotIn(FOG_LABEL, before)

    def test_the_final_report_names_it_and_says_how_to_write_over_it(self):
        report = self.mdcopy("convert", "--collection", "Coast / Signals", "--redo")

        self.assertIn(
            "Hand-edited, not written over: 1 Markdown copy\n"
            f"  {FOG_LABEL}\n"
            "  To write over it: run the same command with --overwrite-hand-edited\n"
            "  What you changed in it by hand is then lost.\n"
            "\n"
            "1 converted, 1 not written over.\n",
            self.final_report(report),
        )

    def test_it_refuses_when_the_copy_is_stale_and_the_stale_copies_are_to_be_redone(self):
        self.replace_the_file_in_zotero()

        report = self.mdcopy("convert", "--collection", "Coast / Signals", "--redo-stale")

        self.assertEqual(self.fog.read_bytes(), self.as_the_user_left_it)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [])
        self.assertIn("Hand-edited, not written over: 1 Markdown copy\n", self.final_report(report))

    def test_with_the_explicit_override_it_is_converted_again(self):
        report = self.mdcopy(
            "convert", made_up.FOG_CITATION_KEY, "--redo", "--overwrite-hand-edited"
        )

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [made_up.FOG_PDF])
        text = self.fog.read_text(encoding="utf-8")
        self.assertIn("A bell is rung", text)
        self.assertNotIn("A bell is tolled", text)
        self.assertNotIn("Hand-edited", self.mdcopy("status").output)

    def test_the_override_alone_converts_nothing_again(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--overwrite-hand-edited")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.fog.read_bytes(), self.as_the_user_left_it)
        self.assertEqual(self.pdfs_sent_to_the_engine(), [])

    def test_the_override_lets_a_copy_edited_during_the_run_be_written_over_too(self):
        self.fog.write_bytes(self.fog.read_bytes().replace(b"A bell is tolled", b"A bell is rung"))
        self.the_user_edits_the_copy_while_the_engine_reads()

        report = self.mdcopy(
            "convert", made_up.FOG_CITATION_KEY, "--redo", "--overwrite-hand-edited"
        )

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertNotIn("A bell is tolled", self.fog.read_text(encoding="utf-8"))

    def test_a_copy_whose_header_cannot_be_read_is_protected_in_the_same_way(self):
        _, body = self.header_and_body(self.fog)
        self.fog.write_text("no header at all\n" + body, encoding="utf-8", newline="\n")
        as_it_was_left = self.fog.read_bytes()

        refused = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(self.fog.read_bytes(), as_it_was_left)
        # The heading says that a body was changed; any other reason is given.
        self.assertIn(
            f"  {FOG_LABEL}\n    The header cannot be read.\n", self.final_report(refused)
        )

        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo", "--overwrite-hand-edited")
        self.assertEqual(self.header_of_the_fog_bells()["title"], "Fog Bells")
