"""`mdcopy status` shows where things stand, from the catalogue alone."""

import sqlite3
import stat

from mdcopy.engine import EngineFailure
from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class StatusAfterARunThatDidNotGetThrough(CommandTest):
    # "Coast" holds four PDFs and an EPUB. In the order of their copies'
    # names: the fog bells are converted; the EPUB of the pilot's handbook
    # cannot be read (the made-up library holds a line of text in its
    # place); its PDF fails in the engine; the library's scan of it is
    # converted; and the user presses Ctrl+C during the harbour lights.

    def setUp(self):
        super().setUp()
        self.engine.will_raise[made_up.PILOT_PDF] = EngineFailure(
            "The engine could not open the file."
        )
        self.engine.will_raise[made_up.LIGHTS_PDF] = KeyboardInterrupt()
        self.mdcopy("convert", "--collection", "Coast")
        self.zotero.requests.clear()

    def test_it_shows_where_things_stand_and_leaves_out_every_count_of_nought(self):
        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        # Everything it prints: the counts by state, the failed files with
        # their reasons and how to try one again, the file the stopped run
        # did not reach with what to do about it, and that Zotero has not
        # been compared yet.
        self.assertEqual(
            report.output,
            f"Library folder: {self.library_folder}\n"
            "\n"
            "Converted: 2 files\n"
            "Failed: 2 files\n"
            f"  Nettle - 1999 - The Pilot's Handbook [{made_up.PILOT_EPUB_KEY}]\n"
            "    The file is not an EPUB.\n"
            f"  Nettle - 1999 - The Pilot's Handbook [{made_up.PILOT_PDF_KEY}]\n"
            "    The engine could not open the file.\n"
            "  To try one again: mdcopy convert <citation-key> --retry-failures\n"
            "Chosen, not converted yet: 1 file\n"
            "  To convert it: run mdcopy convert again, once no run is going\n"
            "\n"
            "No mdcopy refresh recorded yet.\n"
            "  To update the Markdown copies from Zotero: mdcopy refresh\n",
        )

    def test_it_works_with_zotero_closed(self):
        self.zotero.stop()

        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Converted: 2 files", report.output)
        self.assertNotIn("Zotero does not answer", report.text)

    def test_it_asks_zotero_nothing_and_changes_nothing_in_the_library_folder(self):
        before = {file.name: file.read_bytes() for file in self.library_folder.iterdir()}

        self.mdcopy("status")

        self.assert_zotero_was_not_asked()
        self.assertEqual(
            {file.name: file.read_bytes() for file in self.library_folder.iterdir()}, before
        )

    def test_once_the_run_is_finished_nothing_is_left_as_not_converted(self):
        del self.engine.will_raise[made_up.LIGHTS_PDF]
        self.mdcopy("convert", "--collection", "Coast")

        report = self.mdcopy("status")

        self.assertIn("Converted: 3 files\n", report.output)
        self.assertNotIn("Not converted", report.output)


class StatusBeforeAnythingWasConverted(CommandTest):
    def test_it_says_that_nothing_is_converted_yet_and_how_to_convert_one_item(self):
        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            report.output,
            f"Library folder: {self.library_folder}\n"
            "\n"
            "Nothing is converted yet.\n"
            "  To convert one item: mdcopy convert <citation-key>\n",
        )

    def test_the_help_lists_the_status_command(self):
        report = self.mdcopy("--help")

        self.assertIn("status", report.output)


class TheCatalogue(CommandTest):
    def test_it_is_one_file_in_the_tool_data_folder(self):
        self.mdcopy("convert", "--collection", "Harbour")

        in_the_data_folder = {entry.name for entry in self.data_folder.iterdir()}
        self.assertIn("catalogue.sqlite", in_the_data_folder)
        self.assertEqual(
            [name for name in in_the_data_folder if name.startswith("catalogue")],
            ["catalogue.sqlite"],
        )

    def test_nothing_of_it_is_in_the_library_folder(self):
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure("The engine ran out of memory.")
        self.mdcopy("convert", "--collection", "Harbour")
        self.mdcopy("status")

        self.assert_the_library_folder_holds_only_what_belongs_there()

    def test_a_lost_catalogue_costs_no_conversion(self):
        # The copies in the folder speak for themselves.
        self.mdcopy("convert", "--collection", "Harbour")
        (self.data_folder / "catalogue.sqlite").unlink()
        self.engine.asked.clear()

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.engine.asked, [])
        self.assertIn("2 already converted.\n", report.output)
        self.assertIn("Converted: 2 files", self.mdcopy("status").output)

    def test_a_catalogue_the_tool_cannot_read_stops_the_command_with_a_plain_message(self):
        catalogue_file = self.data_folder / "catalogue.sqlite"
        catalogue_file.write_text("this is not a catalogue", encoding="utf-8")

        for command in (("convert", made_up.ALMANAC_CITATION_KEY), ("status",)):
            with self.subTest(command=command):
                report = self.mdcopy(*command)

                self.assert_stopped_with_a_plain_message(
                    report, "cannot read its catalogue", str(catalogue_file)
                )

    def test_a_catalogue_the_tool_cannot_write_to_stops_the_command_with_a_plain_message(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        catalogue_file = self.data_folder / "catalogue.sqlite"
        # Marked "read-only", as Windows calls it; the mark is taken off again
        # when the test is over, so that the temporary folder can be removed.
        catalogue_file.chmod(stat.S_IREAD)
        self.addCleanup(catalogue_file.chmod, stat.S_IREAD | stat.S_IWRITE)

        report = self.mdcopy("convert", made_up.SALT_CITATION_KEY)

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("cannot write to its catalogue", report.errors)
        self.assertIn(str(catalogue_file), report.errors)
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(self.attachments_copied(), {made_up.ALMANAC_ATTACHMENT_KEY})

    def test_a_catalogue_from_another_version_of_the_tool_is_filled_again_from_the_folder(self):
        self.mdcopy("convert", "--collection", "Harbour")
        # A file laid out as the tool laid it out before copies were adopted:
        # one list, with a column this version does not have. This is the one
        # test that makes a catalogue by hand; none reads one.
        catalogue_file = self.data_folder / "catalogue.sqlite"
        catalogue_file.unlink()
        old = sqlite3.connect(catalogue_file)
        old.execute(
            "CREATE TABLE attachments (attachment_key TEXT PRIMARY KEY, label TEXT, "
            "state TEXT, reason TEXT, retry_on_request INTEGER, copy_name TEXT)"
        )
        old.execute("INSERT INTO attachments VALUES ('PDF1BUOY', 'x', 'converted', '', 0, 'x.md')")
        old.commit()
        old.close()

        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Converted: 2 files\n", report.output)
        self.assertNotIn("Traceback", report.text)
