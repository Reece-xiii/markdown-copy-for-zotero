"""`mdcopy convert` with a citation key writes one copy into the library folder."""

from mdcopy.engine import ReadingSettings
from tests.standins import made_up_library as made_up
from tests.standins.engine import Asked
from tests.support import CommandTest


class ConvertOneItemByCitationKey(CommandTest):
    def test_a_citation_key_from_the_library_gives_one_copy_in_the_library_folder(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(len(self.copies()), 1)
        copy = self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)
        (log,) = (self.data_folder / "logs").glob("*.log")
        # Everything it prints: the list, how the copies will be made, the
        # run, and how it ended.
        self.assertEqual(
            report.output,
            "Will convert: 1 file\n"
            f"  {copy.stem}\n"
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
            "\n"
            f"File 1 of 1: {copy.stem}\n"
            "  reading pages: 1 of 3\n"
            "  reading pages: 3 of 3\n"
            "  Converted.\n"
            "\n"
            "1 converted.\n"
            f"Log: {log}\n",
        )

    def test_the_copy_starts_with_a_metadata_header_that_names_the_work_and_its_keys(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["title"], "The Tidewater Almanac: Notes on a Made-up Coast?")
        self.assertEqual(header["citation_key"], "marlowe1987")
        self.assertEqual(header["zotero_item_key"], "TDE2ALMN")
        self.assertEqual(header["zotero_attachment_key"], "PDF7TDEA")

    def test_each_pages_text_follows_its_physical_marker_counted_from_1(self):
        # The engine returns each page by itself, so the tool never sees a page
        # separator of the engine's own. The body is given whole here: the
        # tool's markers are the only thing between the pages.
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        _, body = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(
            body,
            "\n"
            "{1}\n"
            "\n"
            "# The Tidewater Almanac\n"
            "\n"
            "Notes on a made-up coast\n"
            "\n"
            "{2}\n"
            "\n"
            "## 1. The Ferry\n"
            "\n"
            "The ferry at Saltmarsh ran twice a day until the winter of the long tide. "
            "Nobody on the quay could say who had first kept its ledger.\n"
            "\n"
            "{3}\n"
            "\n"
            "The ledger gives the crossings in pencil and the weather in ink.\n"
            "\n"
            "On the last page somebody has drawn a heron.\n",
        )

    def test_a_pages_first_line_keeps_its_indentation(self):
        self.mdcopy("convert", made_up.SALT_CITATION_KEY)

        _, body = self.header_and_body(self.copy_of(made_up.SALT_ATTACHMENT_KEY))
        self.assertIn(
            "\n{2}\n\n    crossing   fare\n    morning    two pence\n\nThe table is in", body
        )
        self.assertTrue(body.endswith("in the ferryman's hand.\n"))

    def test_running_headers_and_footers_are_not_in_the_body(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        _, body = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertNotIn("MARLOWE · THE FERRY", body)
        self.assertNotIn("12", body.splitlines())

    def test_the_engine_is_asked_through_its_seam_for_the_file_zotero_names(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(
            self.engine.asked,
            # Told to read as the settings say when nobody has changed one:
            # the seam's own defaults, with the side margins of the tool's.
            [
                Asked(
                    self.zotero_files[made_up.ALMANAC_ATTACHMENT_KEY],
                    (1, 2, 3),
                    ReadingSettings(margin_sides=8),
                )
            ],
        )

    def test_a_file_name_with_a_percent_sign_reaches_the_engine_unchanged(self):
        # Zotero gives a file's place as a web-style address, in which a percent
        # sign has a meaning of its own. The name must come back out as it was.
        self.mdcopy("convert", made_up.SALT_CITATION_KEY)

        asked_for = self.engine.asked[0].pdf
        self.assertEqual(asked_for.name, "Marlowe - 1987 - Salt Marsh Ledgers 100%20.pdf")
        self.assertEqual(asked_for, self.zotero_files[made_up.SALT_ATTACHMENT_KEY])

    def test_zotero_receives_reading_requests_only_at_the_address_in_the_settings(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        methods = {method for method, _ in self.zotero.requests}
        self.assertEqual(methods, {"GET"})

    def test_a_citation_key_that_begins_another_converts_only_its_own_item(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(self.copies(), [self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)])
        self.mdcopy("convert", made_up.SALT_CITATION_KEY)
        self.copy_of(made_up.SALT_ATTACHMENT_KEY)
        self.assertEqual(len(self.copies()), 2)


class ConvertWhenTheRequestCannotBeMet(CommandTest):
    def test_a_citation_key_that_does_not_exist_gives_a_plain_message_and_writes_nothing(self):
        report = self.mdcopy("convert", "nobody1999")

        self.assert_stopped_with_a_plain_message(
            report, 'No item in Zotero has the citation key "nobody1999".\nNothing was converted.\n'
        )

    def test_an_empty_citation_key_is_refused_before_zotero_is_asked(self):
        report = self.mdcopy("convert", " ")

        self.assert_stopped_with_a_plain_message(
            report,
            "No citation key was given.\n"
            "  To convert one item: mdcopy convert <citation-key>\n",
        )
        self.assert_zotero_was_not_asked()

    def test_convert_with_nothing_after_it_is_told_the_ways_of_choosing(self):
        report = self.mdcopy("convert")

        self.assert_stopped_with_a_plain_message(report)
        # The ways can be mixed, and the last line shows it (the user, 11 December 2026).
        self.assertEqual(
            report.errors,
            "Say what to convert:\n"
            "  mdcopy convert <citation-key>\n"
            '  mdcopy convert --collection "<name>"\n'
            '  mdcopy convert --tag "<tag>"\n'
            "  mdcopy convert --everything\n"
            '  mdcopy convert <citation-key> --collection "<name>" --tag "<tag>"\n'
            "    converts all of these in one run\n"
            "    an item chosen twice is converted once\n"
            "  To see every option: mdcopy convert --help\n",
        )

    def test_mdcopy_with_nothing_after_it_is_told_the_five_commands(self):
        report = self.mdcopy()

        self.assertNotEqual(report.exit_code, 0)
        # A message of the tool's own, in the manner of `mdcopy convert`
        # alone, with no "usage:" line.
        self.assertEqual(
            report.errors,
            "Say what to do, with one of five commands:\n"
            "  mdcopy convert    make a Markdown copy of each PDF and EPUB you choose\n"
            "  mdcopy refresh    update the metadata of the Markdown copies from Zotero\n"
            "  mdcopy status     count the files converted; list those failed or flagged\n"
            "  mdcopy doctor     check Zotero, the engine, the graphics card, memory and disk\n"
            "  mdcopy settings   show the settings, or change one\n"
            "  To see more: mdcopy --help\n",
        )
        self.assertEqual(report.output, "")

    def test_an_option_that_does_not_exist_is_answered_in_two_lines(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--quickly")

        self.assert_stopped_with_a_plain_message(report)
        self.assertEqual(
            report.errors,
            "mdcopy convert: unrecognized arguments: --quickly\n"
            "  To see every option: mdcopy convert --help\n",
        )

    def test_asking_for_help_lists_the_convert_command(self):
        report = self.mdcopy("--help")

        self.assertEqual(report.exit_code, 0)
        # The user's words, 11 December 2026.
        self.assertIn(
            "convert the PDFs and EPUBs you choose: by citation key, collection, tag, or everything",
            " ".join(report.output.split()),
        )

    def test_an_item_with_no_pdf_or_epub_gives_a_plain_message_and_writes_nothing(self):
        report = self.mdcopy("convert", made_up.FERRY_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(
            report, 'The item "quill2003" has no PDF or EPUB file.'
        )

    def test_a_pdf_that_is_not_where_zotero_says_is_named_with_where_it_should_be(self):
        report = self.mdcopy("convert", made_up.HERON_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(report)
        self.assertIn(
            "Cannot be converted: 1 file\n"
            f"  Quill - 2011 - Herons of the Estuary [{made_up.HERON_ATTACHMENT_KEY}]\n"
            "    The file is not where Zotero says it is:\n"
            f"    {self.zotero_files[made_up.HERON_ATTACHMENT_KEY]}\n"
            "\n"
            "1 cannot be converted.\n",
            report.output,
        )


class ConvertWhenZoteroCannotBeRead(CommandTest):
    def test_a_zotero_that_does_not_answer_gives_a_plain_message_and_writes_nothing(self):
        address = self.an_address_where_nothing_answers()
        self.write_settings(library_folder=self.library_folder, zotero_address=address)

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(
            report,
            f"Zotero does not answer at {address}.\n"
            "  To put it right: open Zotero, then run the command again\n",
        )

    def test_a_zotero_whose_local_service_is_switched_off_gives_a_plain_message(self):
        self.zotero.switched_off = True

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(
            report,
            "Zotero's local service is switched off.\n"
            "  To switch it on: in Zotero's settings, under Advanced, tick\n"
            '  "Allow other applications on this computer to communicate with Zotero"\n',
        )


class ConvertWhenTheSettingsAreNotRight(CommandTest):
    def test_without_a_library_folder_the_command_says_how_to_set_one(self):
        self.write_settings(zotero_address=self.zotero.address)

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(
            report,
            "The library folder is not set.\n"
            '  To set it: mdcopy settings library_folder "<folder>"\n',
        )
        self.assert_zotero_was_not_asked()

    def test_a_settings_line_the_tool_cannot_read_stops_the_command_and_is_named(self):
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\nzotero adress\n", encoding="utf-8"
        )

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(
            report,
            "The settings file has a line the tool cannot use.\n"
            f"  {self.settings_file}\n"
            "  Line 2: zotero adress\n"
            "  To put it right: correct or delete that line (name = value)\n",
        )
        self.assert_zotero_was_not_asked()

    def test_a_zotero_address_that_is_not_a_web_address_stops_the_command_and_is_named(self):
        self.write_settings(library_folder=self.library_folder, zotero_address="localhost:23119")

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(
            report, "Line 2: zotero_address = localhost:23119", "http://localhost:23119"
        )

    def test_a_settings_file_saved_by_notepad_with_its_invisible_first_mark_is_read(self):
        # Some Windows programs put an invisible mark (a "BOM") at the very
        # start of a text file. It must not spoil the first line.
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\nzotero_address = {self.zotero.address}\n",
            encoding="utf-8-sig",
        )

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)

    def test_a_settings_file_that_is_not_utf8_stops_the_command_and_says_how_to_save_it(self):
        # An accented letter saved in an older Windows encoding.
        self.settings_file.write_bytes("library_folder = C:\\made up\\bibliothèque\n".encode("cp1252"))

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assert_stopped_with_a_plain_message(report, str(self.settings_file), "UTF-8")
        self.assert_zotero_was_not_asked()
