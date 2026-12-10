"""A copy carries its own record: the tool recognises copies it has no record of, and never redoes them.

"To adopt" is to take in, from its metadata header, a copy the catalogue does
not know. The catalogue is the tool's own record, kept outside the library
folder; it is lost with a new computer or a reinstall, and the copies are not.
"""

import shutil

from tests.standins import made_up_library as made_up
from tests.support import CommandTest

BUOY_LABEL = "Sedge - 2016 - Buoys and Marks [PDF1BUOY]"


class WithTheCatalogueDeleted(CommandTest):
    # "Harbour" holds two PDFs: the buoy book and the loose scan of the tide tables.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour")
        self.copies_as_they_were = {copy: copy.read_bytes() for copy in self.copies()}
        (self.data_folder / "catalogue.sqlite").unlink()
        self.engine.asked.clear()

    def test_the_next_command_adopts_every_copy_and_converts_nothing(self):
        report = self.mdcopy("status")

        self.assertIn("Taken in from the library folder: 2 Markdown copies\n", report.output)
        self.assertIn("Converted: 2 files\n", report.output)
        self.assertEqual(self.engine.asked, [])

    def test_convert_as_the_next_command_adopts_them_and_converts_nothing(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Taken in from the library folder: 2 Markdown copies\n", report.output)
        self.assertIn("2 already converted.\n", report.output)
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(
            {copy: copy.read_bytes() for copy in self.copies()}, self.copies_as_they_were
        )

    def test_copies_outside_what_was_chosen_are_adopted_too(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertIn("Converted: 3 files\n", self.mdcopy("status").output)

    def test_a_copy_is_adopted_once(self):
        self.mdcopy("status")

        report = self.mdcopy("status")

        self.assertNotIn("Taken in", report.output)
        self.assertIn("Converted: 2 files\n", report.output)


class ACopyEditedByHand(CommandTest):
    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour")
        self.copy = self.copy_of(made_up.BUOY_ATTACHMENT_KEY)

    def change_in_the_copy(self, old: str, new: str) -> None:
        text = self.copy.read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.copy.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

    def test_status_lists_it_as_hand_edited(self):
        self.change_in_the_copy("Red to port", "Green to port")

        report = self.mdcopy("status")

        self.assertIn(
            # The heading says it; "the body is not as the tool wrote it" is not said again.
            f"Hand-edited (never written over unasked): 1 Markdown copy\n  {BUOY_LABEL}\n\n",
            report.output,
        )

    def test_it_still_counts_as_converted(self):
        self.change_in_the_copy("Red to port", "Green to port")

        self.assertIn("Converted: 2 files\n", self.mdcopy("status").output)

    def test_edited_before_the_catalogue_was_lost_it_is_still_recognised_afterwards(self):
        self.change_in_the_copy("Red to port", "Green to port")
        (self.data_folder / "catalogue.sqlite").unlink()

        report = self.mdcopy("status")

        self.assertIn(f"Hand-edited (never written over unasked): 1 Markdown copy\n  {BUOY_LABEL}\n", report.output)

    def test_convert_leaves_it_exactly_as_the_user_left_it(self):
        self.change_in_the_copy("Red to port", "Green to port")
        as_the_user_left_it = self.copy.read_bytes()
        self.engine.asked.clear()

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.copy.read_bytes(), as_the_user_left_it)
        self.assertEqual(self.engine.asked, [])
        self.assertIn("2 already converted.\n", report.output)

    def test_a_copy_nobody_has_touched_is_not_hand_edited(self):
        self.assertNotIn("Hand-edited", self.mdcopy("status").output)

    def test_a_change_to_the_header_alone_does_not_make_it_hand_edited(self):
        # A hand edit is a change to the body. A change to a field of the
        # header is not one: the tool's own fields are put back from Zotero
        # by `refresh`, and the body is the user's.
        self.change_in_the_copy('title: "Buoys and Marks"', 'title: "Buoys, Marks and Lights"')

        self.assertNotIn("Hand-edited", self.mdcopy("status").output)

    def test_line_ends_written_the_windows_way_do_not_make_it_hand_edited(self):
        # Some programs, and some ways of syncing, write the end of every line
        # as two characters where the tool writes one. No word has changed.
        text = self.copy.read_text(encoding="utf-8")
        self.copy.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))

        self.assertNotIn("Hand-edited", self.mdcopy("status").output)


class AFileWhoseHeaderCannotBeRead(CommandTest):
    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour")
        self.copy = self.copy_of(made_up.BUOY_ATTACHMENT_KEY)
        _, body = self.header_and_body(self.copy)
        # Somebody has cut the header's first lines away.
        self.copy.write_text('authors: ["Sedge, Ada"]\n---\n' + body, encoding="utf-8", newline="\n")
        self.as_it_was_left = self.copy.read_bytes()
        self.engine.asked.clear()

    def test_status_reports_it_as_hand_edited_and_says_why(self):
        report = self.mdcopy("status")

        self.assertIn(
            f"Hand-edited (never written over unasked): 1 Markdown copy\n  {BUOY_LABEL}\n    The header cannot be read.\n",
            report.output,
        )
        self.assertNotIn("Traceback", report.text)

    def test_it_is_left_alone(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.copy.read_bytes(), self.as_it_was_left)
        self.assertEqual(self.engine.asked, [])

    def test_it_is_still_treated_so_after_the_catalogue_was_lost(self):
        (self.data_folder / "catalogue.sqlite").unlink()

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.copy.read_bytes(), self.as_it_was_left)
        self.assertEqual(self.engine.asked, [])
        self.assertIn(f"Hand-edited (never written over unasked): 1 Markdown copy\n  {BUOY_LABEL}\n", self.mdcopy("status").output)

    def test_a_file_that_is_not_text_at_all_is_treated_the_same(self):
        self.copy.write_bytes(b"\xff\xfe\x00not text")

        report = self.mdcopy("status")

        self.assertIn(f"  {BUOY_LABEL}\n    The header cannot be read.\n", report.output)
        self.assertNotIn("Traceback", report.text)


class ACopyThatIsGoneFromTheFolder(CommandTest):
    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour")
        self.copy_of(made_up.BUOY_ATTACHMENT_KEY).unlink()  # the user deletes the file
        self.engine.asked.clear()

    def test_status_reports_it_and_counts_it_as_not_converted(self):
        report = self.mdcopy("status")

        self.assertIn("Converted: 1 file\n", report.output)
        self.assertIn(
            f"Not converted: 1 file\n  {BUOY_LABEL}\n"
            "    Its Markdown copy is gone from the library folder.\n",
            report.output,
        )

    def test_convert_says_that_a_copy_is_gone_and_makes_it_again_when_it_is_chosen(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertIn("Gone from the library folder: 1 Markdown copy (made again when chosen for conversion)\n", report.output)
        self.assertEqual([asked.pdf.name for asked in self.engine.asked], [made_up.BUOY_PDF])
        self.copy_of(made_up.BUOY_ATTACHMENT_KEY)

    def test_once_it_is_made_again_it_is_converted_like_any_other(self):
        self.mdcopy("convert", "--collection", "Harbour")

        report = self.mdcopy("status")

        self.assertIn("Converted: 2 files\n", report.output)
        self.assertNotIn("Not converted", report.output)
        self.assertNotIn("gone from the library folder", report.output)


class ALibraryFolderTheToolHasNeverSeen(CommandTest):
    def test_on_a_new_computer_the_copies_in_the_folder_are_adopted(self):
        self.mdcopy("convert", "--collection", "Harbour")
        self.engine.asked.clear()
        # A new computer: nothing of the tool's own but the settings.
        new_data_folder = self.temp / "tool data on a new computer"
        new_data_folder.mkdir()
        shutil.copy(self.settings_file, new_data_folder / "settings.txt")
        on_the_new_computer = {"MDCOPY_DATA_DIR": str(new_data_folder)}

        status = self.mdcopy("status", environ=on_the_new_computer)
        report = self.mdcopy("convert", "--collection", "Harbour", environ=on_the_new_computer)

        self.assertIn("Taken in from the library folder: 2 Markdown copies\n", status.output)
        self.assertIn("Converted: 2 files\n", status.output)
        self.assertIn("2 already converted.\n", report.output)
        self.assertEqual(self.engine.asked, [])

    def test_pointed_at_another_library_folder_the_tool_adopts_the_copies_found_there(self):
        # Another folder, filled by another installation of the tool.
        other_folder = self.temp / "another library folder"
        other_data_folder = self.temp / "tool data of another installation"
        other_data_folder.mkdir()
        (other_data_folder / "settings.txt").write_text(
            f"library_folder = {other_folder}\nzotero_address = {self.zotero.address}\n",
            encoding="utf-8",
        )
        self.mdcopy(
            "convert", "--collection", "Harbour", environ={"MDCOPY_DATA_DIR": str(other_data_folder)}
        )
        self.engine.asked.clear()

        self.write_settings(library_folder=other_folder, zotero_address=self.zotero.address)
        status = self.mdcopy("status")
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertIn("Taken in from the library folder: 2 Markdown copies\n", status.output)
        self.assertIn("2 already converted.\n", report.output)
        self.assertEqual(self.engine.asked, [])


class AfterAdoptionTheIndexAgreesWithTheFolder(CommandTest):
    # "Coast / Signals" holds the fog bells and the harbour lights.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Coast / Signals")
        self.index_as_it_was = self.index_file.read_bytes()

    def test_with_the_catalogue_and_the_index_both_lost_the_index_is_made_again(self):
        (self.data_folder / "catalogue.sqlite").unlink()
        self.index_file.unlink()

        self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(self.index_file.read_bytes(), self.index_as_it_was)

    def test_a_copy_that_arrived_from_elsewhere_gets_its_line(self):
        # A copy made on another computer, brought in by a sync.
        elsewhere = self.temp / "another computer"
        shutil.copytree(self.library_folder, elsewhere)
        shutil.rmtree(self.library_folder)
        (self.data_folder / "catalogue.sqlite").unlink()
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        for copy in elsewhere.glob("* [[]*[]].md"):
            shutil.copy(copy, self.library_folder / copy.name)

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assertEqual(len(self.index()), 3)

    def test_a_copy_that_is_gone_loses_its_line(self):
        self.copy_of(made_up.FOG_ATTACHMENT_KEY).unlink()

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )

    def test_a_header_changed_by_hand_reaches_the_index_even_when_status_looked_first(self):
        copy = self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        text = copy.read_text(encoding="utf-8")
        self.assertIn('title: "Fog Bells"', text)
        copy.write_text(
            text.replace('title: "Fog Bells"', 'title: "Fog Bells and Horns"'),
            encoding="utf-8",
            newline="\n",
        )

        self.mdcopy("status")
        self.mdcopy("convert", "--collection", "Coast / Signals")

        titles = {line["zotero_attachment_key"]: line["title"] for line in self.index()}
        self.assertEqual(titles[made_up.FOG_ATTACHMENT_KEY], "Fog Bells and Horns")

    def test_status_changes_nothing_in_the_library_folder(self):
        # `status` may be asked while a run is going on. It adopts what it
        # finds into the catalogue and leaves the folder to `convert`.
        self.index_file.unlink()
        (self.data_folder / "catalogue.sqlite").unlink()
        before = {file.name: file.read_bytes() for file in self.library_folder.iterdir()}

        self.mdcopy("status")

        self.assertEqual(
            {file.name: file.read_bytes() for file in self.library_folder.iterdir()}, before
        )


class AMarkdownFileThatIsNotNamedAsACopy(CommandTest):
    # The library folder may be an Obsidian vault too, with the user's own
    # notes in it. A copy is a file whose name ends with Zotero's key for
    # the attachment in brackets: eight capital letters and digits.

    NOTES = "---\naliases:\n  - reading\nrating: 5\n---\nNotes I keep beside the copies.\n"

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour")
        self.index_as_it_was = self.index_file.read_bytes()
        self.not_copies = [
            self.library_folder / "My own notes.md",
            self.library_folder / "Reading list [draft].md",
            self.library_folder / "Meeting [2024].md",
        ]
        for file in self.not_copies:
            file.write_text(self.NOTES, encoding="utf-8", newline="\n")

    def test_it_is_not_counted_as_a_copy_or_as_hand_edited(self):
        report = self.mdcopy("status")

        self.assertIn("Converted: 2 files\n", report.output)
        self.assertNotIn("Hand-edited", report.output)
        self.assertNotIn("Taken in", report.output)

    def test_it_gets_no_line_in_the_index_whatever_its_own_header_says(self):
        self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(self.index_file.read_bytes(), self.index_as_it_was)

    def test_it_is_left_alone_and_stops_nothing(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        for file in self.not_copies:
            self.assertEqual(file.read_text(encoding="utf-8"), self.NOTES)


class ACopyTheUserHasRenamed(CommandTest):
    def test_with_its_key_still_in_brackets_it_is_the_same_copy(self):
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        copy = self.copy_of(made_up.BUOY_ATTACHMENT_KEY)
        renamed = copy.rename(copy.with_name(f"Sea marks [{made_up.BUOY_ATTACHMENT_KEY}].md"))
        self.engine.asked.clear()

        report = self.mdcopy("convert", "--collection", "Harbour / Signals")
        status = self.mdcopy("status")

        self.assertEqual(self.engine.asked, [])
        self.assertIn("1 already converted.\n", report.output)
        self.assertIn("Converted: 1 file\n", status.output)
        self.assertNotIn("Not converted", status.output)
        self.assertEqual([line["file"] for line in self.index()], [renamed.name])

    def test_two_files_with_the_same_key_count_as_one_converted_attachment(self):
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        copy = self.copy_of(made_up.BUOY_ATTACHMENT_KEY)
        shutil.copy(copy, copy.with_name(f"A second one [{made_up.BUOY_ATTACHMENT_KEY}].md"))

        self.assertIn("Converted: 1 file\n", self.mdcopy("status").output)


class ALibraryFolderThatHasBeenMovedAway(CommandTest):
    # The catalogue knows that copies were in the folder. A folder that is
    # no longer where the setting says must not be quietly made again and
    # filled by converting everything a second time.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour")
        self.library_folder.rename(self.temp / "moved away")
        self.engine.asked.clear()

    def test_convert_stops_and_says_so_before_anything_is_converted(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("The library folder is not there", report.errors)
        self.assertIn(str(self.library_folder), report.errors)
        self.assertIn("The tool last saw 2 Markdown copies in it.", report.errors)
        self.assertEqual(self.engine.asked, [])
        self.assertFalse(self.library_folder.exists())
        self.assertNotIn("Traceback", report.text)

    def test_once_the_user_has_made_the_folder_again_the_copies_are_made_again(self):
        # The message says how to go on if the copies are really lost.
        self.library_folder.mkdir()

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Gone from the library folder: 2 Markdown copies (made again when chosen for conversion)\n", report.output)
        self.assertEqual(len(self.copies()), 2)


class TheLibraryFolderSettingChanged(CommandTest):
    def test_the_copies_of_the_old_folder_are_not_called_gone(self):
        self.mdcopy("convert", "--collection", "Harbour")
        new_folder = self.temp / "a new library folder"
        new_folder.mkdir()
        self.write_settings(library_folder=new_folder, zotero_address=self.zotero.address)

        report = self.mdcopy("status")

        self.assertIn("Nothing is converted yet.\n", report.output)
        self.assertNotIn("Not converted", report.output)
        self.assertNotIn("gone", report.output)

    def test_changing_it_moves_and_copies_nothing(self):
        self.mdcopy("convert", "--collection", "Harbour")
        old_copies = {copy: copy.read_bytes() for copy in self.copies()}
        new_folder = self.temp / "a new library folder"
        self.write_settings(library_folder=new_folder, zotero_address=self.zotero.address)

        self.mdcopy("status")
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual({copy: copy.read_bytes() for copy in old_copies}, old_copies)
        self.assertEqual(
            [file.name for file in new_folder.glob("*[[]*[]].md")],
            ["Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA].md"],
        )

    def test_back_at_the_old_folder_its_copies_are_adopted_again(self):
        self.mdcopy("convert", "--collection", "Harbour")
        self.write_settings(
            library_folder=self.temp / "a new library folder", zotero_address=self.zotero.address
        )
        self.mdcopy("status")
        self.write_settings(library_folder=self.library_folder, zotero_address=self.zotero.address)
        self.engine.asked.clear()

        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertIn("2 already converted.\n", report.output)
        self.assertEqual(self.engine.asked, [])


class StatusWhenTheLibraryFolderIsNotThere(CommandTest):
    def test_the_copies_are_not_taken_for_gone(self):
        # A drive that is not plugged in must not make every copy "gone".
        self.mdcopy("convert", "--collection", "Harbour")
        away = self.temp / "unplugged"
        self.library_folder.rename(away)

        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn(
            "Not there now. What follows is what the tool last saw in it.\n", report.output
        )
        self.assertIn("Converted: 2 files\n", report.output)
        self.assertNotIn("gone from the library folder", report.output)

    def test_status_without_a_library_folder_set_still_answers(self):
        self.write_settings(zotero_address=self.zotero.address)

        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Nothing is converted yet.\n", report.output)
        self.assertIn("The library folder is not set", report.output)
