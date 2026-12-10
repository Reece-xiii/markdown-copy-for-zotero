"""`_index.jsonl`: one line for each copy in the library folder, and for nothing else."""

import json

from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class TheIndex(CommandTest):
    def test_there_is_one_line_for_each_copy(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        self.assertEqual(
            [line["file"] for line in self.index()],
            [
                "Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA].md",
                "Okafor and Lindqvist - 2014 - Harbour Lights [PDF4LGHT].md",
            ],
        )

    def test_a_line_is_the_file_name_and_the_fields_of_the_copys_header(self):
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        copy = self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY)
        header, _ = self.header_and_body(copy)
        # `(line,) = ...` takes the one line out of the list, and fails the
        # test if the index has more lines than one, or none.
        (line,) = self.index()
        self.assertEqual(line, {"file": copy.name, **header})
        self.assertEqual(list(line), ["file", *header])

    def test_the_abstract_is_in_the_index(self):
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        (line,) = self.index()
        self.assertIn("a study of \"keepers\" and their ledgers", line["abstract"])

    def test_every_line_is_one_json_object_on_a_line_of_its_own(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        text = self.index_file.read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\n"))
        lines = text.split("\n")[:-1]
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertIsInstance(json.loads(line), dict)

    def test_running_convert_again_keeps_one_line_for_a_copy_that_is_up_to_date(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        lines_after_the_first_run = self.index_file.read_bytes()

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(self.index_file.read_bytes(), lines_after_the_first_run)

    def test_a_copy_made_again_after_the_user_deleted_it_has_one_line_with_what_zotero_says_now(self):
        # Until `convert` can be asked to convert a copy again, this is the
        # one way a copy is written a second time under the same name.
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).unlink()
        self.in_zotero(made_up.ALMANAC_ITEM_KEY)["abstractNote"] = "Tides, ferries and a heron."

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        (line,) = self.index()
        self.assertEqual(line["abstract"], "Tides, ferries and a heron.")
        self.assertEqual(line["file"], "Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA].md")

    def test_a_copy_that_has_gone_from_the_folder_is_not_named_in_the_index(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).unlink()  # the user deletes the file

        self.mdcopy("convert", made_up.SALT_CITATION_KEY)

        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assertEqual(len(self.index()), 2)

    def test_a_line_that_cannot_be_read_is_dropped_and_the_others_are_kept(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        with self.index_file.open("a", encoding="utf-8") as index:
            index.write('{"file": "half a li\n')  # as a sync that went wrong might leave it

        report = self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assertEqual(len(self.index()), 2)

    def test_an_index_with_bytes_that_are_not_text_does_not_stop_a_conversion(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        with self.index_file.open("ab") as index:  # "ab": add raw bytes at the end
            index.write(b'{"file": "damaged \xff\xfe line.md"}\n')

        report = self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assertEqual(len(self.index()), 2)

    def test_a_line_that_names_something_other_than_a_copy_in_the_folder_is_dropped(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        elsewhere = self.temp / "elsewhere.md"
        elsewhere.write_text("not in the library folder", encoding="utf-8")
        with self.index_file.open("a", encoding="utf-8") as index:
            index.write(json.dumps({"file": str(elsewhere)}) + "\n")
            index.write(json.dumps({"file": "_README.md"}) + "\n")

        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )


class ACopyThatLostItsLine(CommandTest):
    # A run that is cut off after writing a copy and before writing its line
    # leaves the copy with no line. So does an index that was deleted.
    # "Coast / Signals" holds the fog bells and the harbour lights.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Coast / Signals")
        self.index_as_it_was = self.index_file.read_bytes()
        self.engine.asked.clear()

    def test_it_gets_its_line_back_at_the_next_run_and_is_not_converted_again(self):
        _first_line, _, the_rest = self.index_as_it_was.partition(b"\n")
        self.index_file.write_bytes(the_rest)

        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.index_file.read_bytes(), self.index_as_it_was)
        self.assertEqual(self.engine.asked, [])

    def test_an_index_that_was_deleted_is_made_again_from_the_copies(self):
        self.index_file.unlink()

        self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(self.index_file.read_bytes(), self.index_as_it_was)

    def test_any_run_that_gets_as_far_as_converting_gives_the_line_back(self):
        self.index_file.unlink()

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assertEqual(len(self.index()), 3)

    def test_a_file_whose_header_is_not_as_the_tool_writes_it_gets_no_line_and_stops_nothing(self):
        notes = self.library_folder / "Somebody - 2020 - My Own Notes [ABCD2345].md"
        notes.write_text("Notes I typed myself, with no header.\n", encoding="utf-8")
        half_a_header = self.library_folder / "Somebody - 2021 - Cut Short [ABCD2346].md"
        half_a_header.write_text('---\ntitle: "Cut short"\nauthors: [', encoding="utf-8")

        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.index_file.read_bytes(), self.index_as_it_was)
        self.assertNotIn("Traceback", report.text)
