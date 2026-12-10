"""A metadata header that another program has laid out differently is still read.

The tool writes a header with one field to a line, each value as JSON. When a
property is edited in Obsidian, Obsidian writes the whole header out again in
its own layout. The rules these tests go by, and where they come from, are in
`tests/standins/obsidian.py`, which lays a header out as Obsidian does.
"""

from tests.standins import made_up_library as made_up
from tests.standins.obsidian import as_obsidian_writes_it
from tests.support import CommandTest


class LaidOutByOtherPrograms(CommandTest):
    def lose_the_catalogue_and_the_index(self) -> None:
        (self.data_folder / "catalogue.sqlite").unlink()
        self.index_file.unlink()

    def line_in_the_index(self, attachment_key: str) -> dict:
        return next(
            line for line in self.index() if line["zotero_attachment_key"] == attachment_key
        )


class AHeaderThatObsidianHasRewritten(LaidOutByOtherPrograms):
    def test_a_list_with_an_entry_to_a_line_after_a_hyphen_is_read(self):
        # The buoy book's header, written out as Obsidian would write it.
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        line_as_it_was = self.line_in_the_index(made_up.BUOY_ATTACHMENT_KEY)
        self.rewrite_the_header(
            made_up.BUOY_ATTACHMENT_KEY,
            "title: Buoys and Marks\n"
            "authors:\n"
            "  - Sedge, Ada\n"
            "year: 2016\n"
            "item_type: book\n"
            "publication:\n"
            "doi:\n"
            "isbn:\n"
            "citation_key: sedge2016\n"
            "zotero_item_key: BUOY9MRK\n"
            "zotero_attachment_key: PDF1BUOY\n"
            "zotero_link: zotero://select/library/items/BUOY9MRK\n"
            "collections:\n"
            "  - Harbour / Signals\n"
            "zotero_tags:\n"
            "abstract:\n"
            "source_file: Sedge - 2016 - Buoys and Marks.pdf\n"
            "source_format: pdf\n"
            f"converter_tool: {header['converter_tool']}\n"
            "converter_engine: stand-in engine 1\n"
            "reading_mode: forced OCR on\n"
            "mathematics_reading: off\n"
            "keep_pictures: off\n"
            "page_batch_size: 100\n"
            "low_video_memory: off\n"
            "margin_sides: 8\n"
            "margin_top: 0\n"
            "margin_bottom: 0\n"
            "converted_on: 2027-03-14\n"
            "page_count: 1\n"
            "pages_read_from_image: 1\n"
            "pages_read_from_pdf_text: 0\n"
            "printed_pages_read: 0\n"
            "printed_pages_inferred: 0\n"
            "printed_pages_none: 1\n"
            "flags:\n"
            "warnings:\n"
            "zotero_version: 41\n"
            "source_fingerprint: md5:0123456789abcdef0123456789abcdef\n"
            f"body_fingerprint: {header['body_fingerprint']}",
        )
        self.lose_the_catalogue_and_the_index()

        report = self.mdcopy("convert", "--collection", "Harbour / Signals")

        self.assertIn("1 already converted.\n", report.output)
        self.assertEqual(self.line_in_the_index(made_up.BUOY_ATTACHMENT_KEY), line_as_it_was)
        self.assertNotIn("Hand-edited", self.mdcopy("status").output)

    def test_every_field_of_an_awkward_header_comes_back_as_it_was_written(self):
        # The harbour lights have every field, a title with a colon in it, and
        # an abstract of several lines, one of them three dashes.
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)
        index_as_it_was = self.index_file.read_bytes()
        header, _ = self.header_and_body(self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY))
        in_obsidians_layout = as_obsidian_writes_it(header)
        self.assertIn("\nabstract: |-\n  Who kept the harbour lights", in_obsidians_layout)
        self.assertIn("\nauthors:\n  - Okafor, Ines\n  - Lindqvist, Tove\n", in_obsidians_layout)
        self.rewrite_the_header(made_up.LIGHTS_ATTACHMENT_KEY, in_obsidians_layout)
        self.lose_the_catalogue_and_the_index()

        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        self.assertEqual(self.index_file.read_bytes(), index_as_it_was)
        self.assertNotIn("Hand-edited", self.mdcopy("status").output)

    def test_a_parentless_copys_header_comes_back_as_it_was_written(self):
        # Mostly empty fields, and a flag.
        self.mdcopy("convert", "--tag", "tides")
        index_as_it_was = self.index_file.read_bytes()
        for attachment_key in (made_up.LOOSE_ATTACHMENT_KEY, made_up.PILOT_SCAN_KEY):
            header, _ = self.header_and_body(self.copy_of(attachment_key))
            self.rewrite_the_header(attachment_key, as_obsidian_writes_it(header))
        self.lose_the_catalogue_and_the_index()

        self.mdcopy("convert", "--tag", "tides")

        self.assertEqual(self.index_file.read_bytes(), index_as_it_was)

    def test_a_property_changed_in_obsidian_is_what_the_index_then_says(self):
        # The index says what the header says. For a field of the tool's own
        # that lasts until the next `refresh`, which puts Zotero's value back
        # in both (spec SQ-35).
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        header["title"] = "Buoys, Marks and Lights"
        self.rewrite_the_header(made_up.BUOY_ATTACHMENT_KEY, as_obsidian_writes_it(header))

        self.mdcopy("convert", "--collection", "Harbour / Signals")

        self.assertEqual(
            self.line_in_the_index(made_up.BUOY_ATTACHMENT_KEY)["title"], "Buoys, Marks and Lights"
        )
        self.assertNotIn("Hand-edited", self.mdcopy("status").output)

    def test_text_that_needs_quotation_marks_in_obsidian_comes_back_as_text(self):
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        header["title"] = "1984"  # would read as a number
        header["publication"] = '"Marks" Quarterly'  # begins with a double quotation mark
        header["authors"] = ["Sedge, Ada", "[Anonymous]", "true"]
        in_obsidians_layout = as_obsidian_writes_it(header)
        self.assertIn('title: "1984"\nauthors:\n', in_obsidians_layout)
        self.assertIn("\npublication: '\"Marks\" Quarterly'\n", in_obsidians_layout)
        self.rewrite_the_header(made_up.BUOY_ATTACHMENT_KEY, in_obsidians_layout)
        self.lose_the_catalogue_and_the_index()

        self.mdcopy("convert", "--collection", "Harbour / Signals")

        line = self.line_in_the_index(made_up.BUOY_ATTACHMENT_KEY)
        self.assertEqual(line["title"], "1984")
        self.assertEqual(line["publication"], '"Marks" Quarterly')
        self.assertEqual(line["authors"], ["Sedge, Ada", "[Anonymous]", "true"])


class OtherWaysObsidianMayWriteAField(LaidOutByOtherPrograms):
    # Less usual layouts that Obsidian's way of writing YAML allows for.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        self.header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))

    def header_with(self, lines_for: dict[str, str]) -> str:
        """The header in Obsidian's layout, but with these fields written exactly as given."""
        lines = []
        for name, value in self.header.items():
            if name in lines_for:
                lines.append(lines_for[name])
            else:
                lines.append(as_obsidian_writes_it({name: value}))
        return "\n".join(lines)

    def line_after_rewriting(self, lines_for: dict[str, str]) -> dict:
        self.rewrite_the_header(made_up.BUOY_ATTACHMENT_KEY, self.header_with(lines_for))
        self.lose_the_catalogue_and_the_index()
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        return self.line_in_the_index(made_up.BUOY_ATTACHMENT_KEY)

    def test_single_quotation_marks_a_line_that_is_a_comment_and_an_empty_line_are_read(self):
        line = self.line_after_rewriting(
            {"title": "# corrected by hand\n\ntitle: 'Buoys, and the keeper''s marks'"}
        )

        self.assertEqual(line["title"], "Buoys, and the keeper's marks")

    def test_a_list_with_its_hyphens_at_the_margin_is_read(self):
        line = self.line_after_rewriting({"zotero_tags": "zotero_tags:\n- buoys\n- sea marks"})

        self.assertEqual(line["zotero_tags"], ["buoys", "sea marks"])

    def test_text_of_several_lines_keeps_its_line_ends_as_the_sign_after_the_bar_says(self):
        for sign, expected in (
            ("|-", "Red to port.\n\nGreen to starboard."),
            ("|", "Red to port.\n\nGreen to starboard.\n"),
            ("|+", "Red to port.\n\nGreen to starboard.\n\n"),
        ):
            with self.subTest(sign=sign):
                line = self.line_after_rewriting(
                    {"abstract": f"abstract: {sign}\n  Red to port.\n\n  Green to starboard.\n"}
                )

                self.assertEqual(line["abstract"], expected)

    def test_text_whose_first_line_begins_with_a_space_says_how_far_it_is_set_in(self):
        line = self.line_after_rewriting({"abstract": "abstract: |2-\n   Red to port.\n  Green."})

        self.assertEqual(line["abstract"], " Red to port.\nGreen.")

    def test_backslashes_inside_double_quotation_marks_stand_for_what_yaml_says(self):
        # \x3a is a colon, \t a tab, \_ a space that does not break
        # (character number A0, written with `chr` so that it can be seen).
        line = self.line_after_rewriting({"title": 'title: "Buoys\\x3a marks\\tand\\_lights"'})

        self.assertEqual(line["title"], "Buoys: marks\tand" + chr(0xA0) + "lights")


class ALayoutTheToolDoesNotRead(LaidOutByOtherPrograms):
    # The reader does not guess. A header written in a way that neither the
    # tool nor Obsidian writes makes the file one the tool leaves alone, as
    # hand-edited. A wrong reading would be worse than none.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        self.header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        self.engine.asked.clear()

    def test_each_of_these_makes_the_header_one_that_cannot_be_read(self):
        not_read = {
            "text in quotation marks that runs over a second line": (
                'abstract: "Red to port on the way in,\n  green to starboard."'
            ),
            "text folded to a width": "abstract: >-\n  Red to port,\n  green to starboard.",
            "named values inside a field": "abstract:\n  name: The Quarterly\n  year: 2016",
            "a list in brackets without quotation marks": "abstract: [Sedge, Marlowe]",
            "a list in brackets with a comma at its end": 'abstract: ["Sedge", "Marlowe",]',
            "a comment after a value": "abstract: The Quarterly # the 2016 volume",
            "a comment in place of a value": "abstract: # none",
            "a list inside a list": "abstract:\n  - - Sedge",
            "a comment in place of an entry": "abstract:\n  - # nobody",
            "a colon and a space in text without quotation marks": "abstract: Buoys: a study",
        }
        for what, lines in not_read.items():
            with self.subTest(what):
                header_lines = "\n".join(
                    lines if name == "abstract" else as_obsidian_writes_it({name: value})
                    for name, value in self.header.items()
                )
                self.rewrite_the_header(made_up.BUOY_ATTACHMENT_KEY, header_lines)

                report = self.mdcopy("status")

                self.assertIn("The header cannot be read.", report.output)
                self.assertNotIn("Traceback", report.text)

    def test_the_file_is_left_exactly_as_it_is(self):
        self.rewrite_the_header(made_up.BUOY_ATTACHMENT_KEY, "abstract: >-\n  Red to port.")
        as_it_was_left = self.copy_of(made_up.BUOY_ATTACHMENT_KEY).read_bytes()

        report = self.mdcopy("convert", "--collection", "Harbour / Signals")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.copy_of(made_up.BUOY_ATTACHMENT_KEY).read_bytes(), as_it_was_left)


class FieldsTheUserHasAdded(LaidOutByOtherPrograms):
    # The tool owns the fields it writes, not the whole header (the user's
    # decision of 5 December 2026). Properties the user adds in Obsidian sit in
    # the same header. They must not stop the tool reading it, and they are in
    # the copy's line of the index like any field.

    THE_USERS_OWN = (
        "reading status: half way\n"
        "状态: 已读\n"
        "rating: 4\n"
        "done: true\n"
        "due: 2026-12-24\n"
        "seen: 2026-12-05T10:30:00\n"
        "related:\n"
        '  - "[[Tide Tables]]"\n'
        "tags:\n"
        "  - sea marks"
    )

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Harbour / Signals")
        self.header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        self.engine.asked.clear()

    def add_to_the_header(self, lines: str) -> None:
        self.rewrite_the_header(
            made_up.BUOY_ATTACHMENT_KEY, as_obsidian_writes_it(self.header) + "\n" + lines
        )

    def test_the_header_is_still_read_and_the_copy_is_not_hand_edited(self):
        self.add_to_the_header(self.THE_USERS_OWN)

        report = self.mdcopy("status")

        self.assertIn("Converted: 1 file\n", report.output)
        self.assertNotIn("Hand-edited", report.output)

    def test_they_are_in_the_copys_line_of_the_index_after_the_tools_own(self):
        self.add_to_the_header(self.THE_USERS_OWN)

        self.mdcopy("convert", "--collection", "Harbour / Signals")

        line = self.line_in_the_index(made_up.BUOY_ATTACHMENT_KEY)
        self.assertEqual(line["title"], "Buoys and Marks")
        self.assertEqual(
            {name: line[name] for name in list(line)[len(self.header) + 1 :]},
            {
                "reading status": "half way",
                "状态": "已读",
                "rating": 4,
                "done": True,
                "due": "2026-12-24",
                "seen": "2026-12-05T10:30:00",
                "related": ["[[Tide Tables]]"],
                "tags": ["sea marks"],
            },
        )

    def test_a_field_called_file_does_not_take_the_place_of_the_copys_file_name(self):
        # In the index, `file` is the tool's own: it names the copy.
        self.add_to_the_header("file: a note of my own")
        name = self.copy_of(made_up.BUOY_ATTACHMENT_KEY).name

        self.mdcopy("convert", "--collection", "Harbour / Signals")
        self.mdcopy("convert", "--collection", "Harbour / Signals")

        self.assertEqual([line["file"] for line in self.index()], [name])
        self.assertEqual(self.engine.asked, [])
