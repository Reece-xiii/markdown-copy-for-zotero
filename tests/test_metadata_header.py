"""The metadata header at the top of a copy: the fields from Zotero and the fields about the conversion."""

import re

from tests.standins import made_up_library as made_up
from tests.standins.made_up_library import creator
from tests.support import CommandTest


class TheFieldsFromZotero(CommandTest):
    def header_of(self, citation_key: str, attachment_key: str) -> dict:
        report = self.mdcopy("convert", citation_key)
        self.assertEqual(report.exit_code, 0, report.text)
        header, _ = self.header_and_body(self.copy_of(attachment_key))
        return header

    def header_of_the_article(self) -> dict:
        return self.header_of(made_up.LIGHTS_CITATION_KEY, made_up.LIGHTS_ATTACHMENT_KEY)

    def header_of_the_book(self) -> dict:
        return self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)

    def test_an_article_carries_what_zotero_knows_about_it(self):
        header = self.header_of_the_article()

        self.assertEqual(header["title"], "Signals and Their Keepers: A Study of Harbour Lights")
        self.assertEqual(header["authors"], ["Okafor, Ines", "Lindqvist, Tove"])
        self.assertEqual(header["year"], 2014)
        self.assertEqual(header["item_type"], "journalArticle")
        self.assertEqual(header["publication"], "Journal of Made-up Coasts")
        self.assertEqual(header["doi"], "10.5555/jmc.2014.0042")
        self.assertEqual(header["citation_key"], "okaforSignalsTheirKeepers2014")
        self.assertEqual(header["zotero_item_key"], "LGHT5ART")
        self.assertEqual(header["zotero_attachment_key"], "PDF4LGHT")
        # Not `tags`: Obsidian takes a field of that name for its own tags,
        # which cannot have a space in them. Zotero's can.
        self.assertEqual(header["zotero_tags"], ["lighthouses", "signals"])
        self.assertNotIn("tags", header)

    def test_a_collection_is_named_with_the_collections_it_sits_in(self):
        # Zotero gives an item the keys of its collections. The header gives
        # their names, because the same name can occur under different parents.
        header = self.header_of_the_article()

        self.assertEqual(header["collections"], ["Coast / Signals", "To read"])

    def test_the_link_opens_the_item_in_zotero(self):
        header = self.header_of_the_article()

        self.assertEqual(header["zotero_link"], "zotero://select/library/items/LGHT5ART")

    def test_an_abstract_with_awkward_characters_arrives_whole_and_stays_on_its_line(self):
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)
        copy = self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY)

        header, body = self.header_and_body(copy)
        self.assertEqual(
            header["abstract"],
            'Who kept the harbour lights, and how: a study of "keepers" and their ledgers.\n'
            "---\n"
            "The second paragraph has a line separator\u2028in the middle of it.",
        )
        # The line of dashes inside the abstract did not end the header early.
        self.assertTrue(body.startswith("\n{1}\n"), body[:40])
        # Some programs take the invisible line separator for the end of a
        # line, so it must not stand in the header as itself.
        text = copy.read_text(encoding="utf-8")
        self.assertNotIn("\u2028", text[: text.index("\n{1}\n")])

    def test_invisible_characters_that_yaml_does_not_allow_are_written_as_escapes(self):
        # Text saved from the web can carry invisible "control" characters. A
        # strict YAML reader refuses a whole header that has one in it as
        # itself. chr(0x92) and chr(0x7F) are two of them; chr(0xD83D) is half
        # of a character that has lost its other half.
        abstract = "The keeper" + chr(0x92) + "s ledger" + chr(0x7F) + " survives" + chr(0xD83D)
        self.in_zotero(made_up.LIGHTS_ITEM_KEY)["abstractNote"] = abstract

        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)
        copy = self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY)

        header, _ = self.header_and_body(copy)
        self.assertEqual(header["abstract"], abstract)
        text = copy.read_text(encoding="utf-8")
        self.assertNotIn(chr(0x92), text)
        self.assertNotIn(chr(0x7F), text)
        (line,) = self.index()
        self.assertEqual(line["abstract"], abstract)
        self.assertNotIn(chr(0x92), self.index_file.read_text(encoding="utf-8"))

    def test_a_book_has_its_isbn_and_nothing_where_zotero_has_nothing(self):
        header = self.header_of_the_book()

        self.assertEqual(header["authors"], ["Marlowe, Ada"])
        self.assertEqual(header["year"], 1987)
        self.assertEqual(header["item_type"], "book")
        self.assertEqual(header["isbn"], "978-0-0000-0000-2")
        self.assertIsNone(header["publication"])
        self.assertIsNone(header["doi"])
        self.assertIsNone(header["abstract"])
        self.assertEqual(header["collections"], [])
        self.assertEqual(header["zotero_tags"], [])

    def test_a_chapters_publication_is_the_book_it_is_in(self):
        chapter = self.in_zotero(made_up.ALMANAC_ITEM_KEY)
        chapter["itemType"] = "bookSection"
        chapter["bookTitle"] = "Coasts That Never Were"

        header = self.header_of_the_book()

        self.assertEqual(header["publication"], "Coasts That Never Were")

    def test_a_work_with_no_date_has_no_year(self):
        del self.in_zotero(made_up.ALMANAC_ITEM_KEY)["date"]

        self.assertIsNone(self.header_of_the_book()["year"])

    def test_the_authors_are_the_ones_the_file_name_goes_by_each_family_name_first(self):
        self.in_zotero(made_up.ALMANAC_ITEM_KEY)["creators"] = [
            creator("Ada", "Marlowe"),
            {"creatorType": "author", "name": "Saltmarsh Harbour Board"},
            creator("Tom", "Quill", "translator"),
        ]

        self.assertEqual(
            self.header_of_the_book()["authors"], ["Marlowe, Ada", "Saltmarsh Harbour Board"]
        )


class TheFieldsAboutTheConversion(CommandTest):
    def setUp(self):
        super().setUp()
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))

    def test_the_source_is_named_by_its_file_name_and_format_not_by_where_it_is(self):
        # A full path would say where things are on one computer; the folder
        # may be shared.
        self.assertEqual(self.header["source_file"], "Marlowe - 1987 - The Tidewater Almanac.pdf")
        self.assertEqual(self.header["source_format"], "pdf")

    def test_the_converter_is_the_tool_and_the_engine_with_their_versions(self):
        self.assertRegex(self.header["converter_tool"], r"^mdcopy \d+\.\d+(\.\d+)?$")
        self.assertEqual(self.header["converter_engine"], "stand-in engine 1")

    def test_the_day_of_the_conversion_is_recorded(self):
        self.assertEqual(self.header["converted_on"], "2027-03-14")

    def test_the_number_of_pages_is_recorded(self):
        self.assertEqual(self.header["page_count"], 3)

    def test_where_no_page_has_a_printed_number_that_can_be_trusted_the_header_says_so(self):
        # The almanac has one number, on one page, which is no run. What the
        # header says when pages do have numbers is in
        # tests/test_printed_page_numbers.py.
        self.assertEqual(self.header["printed_pages_read"], 0)
        self.assertEqual(self.header["printed_pages_inferred"], 0)
        self.assertEqual(self.header["printed_pages_none"], 3)

    def test_flags_and_warnings_are_there_and_empty(self):
        self.assertEqual(self.header["flags"], [])
        self.assertEqual(self.header["warnings"], [])


class TheCopysOwnRecord(CommandTest):
    # Three fields let the tool recognise a copy it has no record of: Zotero's
    # version of the item, and a fingerprint each of the source file and of
    # the body. A fingerprint is a short code worked out from the contents.

    def header_of(self, citation_key: str, attachment_key: str) -> dict:
        self.mdcopy("convert", citation_key)
        header, _ = self.header_and_body(self.copy_of(attachment_key))
        return header

    def test_the_header_holds_zoteros_version_of_the_item(self):
        # In the made-up library every item is at version 41, every attachment at 42.
        header = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)

        self.assertEqual(header["zotero_version"], 41)

    def test_a_parentless_copy_holds_the_version_of_the_attachment_itself(self):
        self.mdcopy("convert", "--collection", "Harbour")

        header, _ = self.header_and_body(self.copy_of(made_up.LOOSE_ATTACHMENT_KEY))
        self.assertEqual(header["zotero_version"], 42)

    def test_the_fingerprint_of_the_source_file_is_the_checksum_zotero_keeps(self):
        header = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)

        self.assertEqual(header["source_fingerprint"], "md5:0123456789abcdef0123456789abcdef")

    def test_where_zotero_keeps_no_checksum_the_tool_works_one_out_from_the_file(self):
        # Every made-up PDF holds the same few bytes. Their MD5 checksum,
        # worked out apart from the tool, is the one below.
        del self.in_zotero(made_up.ALMANAC_ATTACHMENT_KEY)["md5"]

        header = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)

        self.assertEqual(header["source_fingerprint"], "md5:8fa92249bf367fac550f117ddd1be1cf")

    def test_the_fingerprint_of_the_body_tells_one_body_from_another(self):
        almanac = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)
        salt = self.header_of(made_up.SALT_CITATION_KEY, made_up.SALT_ATTACHMENT_KEY)

        for header in (almanac, salt):
            self.assertRegex(header["body_fingerprint"], r"^md5:[0-9a-f]{32}$")
        self.assertNotEqual(almanac["body_fingerprint"], salt["body_fingerprint"])

    def test_the_same_body_has_the_same_fingerprint_whatever_the_header_says(self):
        first = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).unlink()
        self.in_zotero(made_up.ALMANAC_ITEM_KEY)["abstractNote"] = "Tides, ferries and a heron."

        again = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)

        self.assertEqual(again["body_fingerprint"], first["body_fingerprint"])

    def test_the_three_fields_are_in_the_copys_line_of_the_index_too(self):
        header = self.header_of(made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY)

        (line,) = self.index()
        for field in ("zotero_version", "source_fingerprint", "body_fingerprint"):
            self.assertEqual(line[field], header[field])


class TheShapeOfTheHeader(CommandTest):
    def test_the_fields_have_the_specs_names_in_the_specs_order(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(
            list(header),
            [
                "title",
                "authors",
                "year",
                "item_type",
                "publication",
                "doi",
                "isbn",
                "citation_key",
                "zotero_item_key",
                "zotero_attachment_key",
                "zotero_link",
                "collections",
                "zotero_tags",
                "abstract",
                "source_file",
                "source_format",
                "converter_tool",
                "converter_engine",
                "reading_mode",
                "mathematics_reading",
                "keep_pictures",
                "page_batch_size",
                "low_video_memory",
                "margin_sides",
                "margin_top",
                "margin_bottom",
                "converted_on",
                "page_count",
                "pages_read_from_image",
                "pages_read_from_pdf_text",
                "printed_pages_read",
                "printed_pages_inferred",
                "printed_pages_none",
                "flags",
                "warnings",
                "zotero_version",
                "source_fingerprint",
                "body_fingerprint",
            ],
        )

    def test_every_field_is_one_that_obsidians_properties_panel_can_show(self):
        # The panel shows text, numbers and lists. It cannot show a field that
        # holds named values inside it, so the header has none.
        for citation_key, attachment_key in (
            (made_up.LIGHTS_CITATION_KEY, made_up.LIGHTS_ATTACHMENT_KEY),
            (made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_ATTACHMENT_KEY),
        ):
            self.mdcopy("convert", citation_key)
            header, _ = self.header_and_body(self.copy_of(attachment_key))
            for name, value in header.items():
                if isinstance(value, list):
                    for entry in value:
                        self.assertIsInstance(entry, str, name)
                else:
                    self.assertIsInstance(value, (str, int, type(None)), name)

    def test_no_field_has_a_name_obsidian_keeps_for_itself(self):
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        header, _ = self.header_and_body(self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY))
        for obsidians_own in ("tags", "tag", "aliases", "alias", "cssclasses", "cssclass"):
            self.assertNotIn(obsidians_own, header)

    def test_the_header_is_front_matter_with_one_field_on_each_line(self):
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        text = self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY).read_text(encoding="utf-8")
        lines = text[: text.index("\n{1}\n")].split("\n")
        self.assertEqual(lines[0], "---")
        self.assertEqual(lines[-2:], ["---", ""])
        for line in lines[1:-2]:
            self.assertTrue(re.match(r"^[a-z_]+: \S", line), line)
