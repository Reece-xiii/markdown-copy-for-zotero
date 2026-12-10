"""`_README.md`: the library folder tells an agent how to find, read and cite, and what not to trust."""

import re

from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class TheFolderReadme(CommandTest):
    def setUp(self):
        super().setUp()
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.readme_file = self.library_folder / "_README.md"
        self.readme = self.readme_file.read_text(encoding="utf-8")

    def section(self, heading: str) -> str:
        """The text under one heading of the README, up to the next heading."""
        _, found, rest = self.readme.partition(f"\n## {heading}\n")
        self.assertTrue(found, f'the README has no section "{heading}"')
        return rest.partition("\n## ")[0]

    def test_it_has_the_sections_the_spec_names_in_that_order(self):
        self.assertEqual(
            re.findall(r"^## (.+)$", self.readme, flags=re.MULTILINE),
            [
                "What this folder is",
                "Finding",
                "Reading",
                "Citing",
                "What not to trust",
                "Flags",
                "Credit and licence",
            ],
        )

    def test_it_says_that_the_copies_are_converted_and_not_clean(self):
        self.assertIn("converted, not clean", self.section("What this folder is"))

    def test_finding_points_to_the_index_and_names_the_fields_to_search(self):
        finding = self.section("Finding")

        self.assertIn("`_index.jsonl`", finding)
        for field in (
            "file",
            "authors",
            "year",
            "title",
            "citation_key",
            "zotero_tags",
            "collections",
        ):
            self.assertIn(f"`{field}`", finding)

    def test_every_header_field_it_names_is_one_a_copy_has_or_a_later_ticket_writes(self):
        # A field name is a word in backticks with an underscore in it, or one
        # of the short names. This catches a README left behind by a renamed field.
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)
        header, _ = self.header_and_body(self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY))
        written_by_later_tickets = set()
        not_fields = {"_index.jsonl", "_README.md"}

        named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", self.readme)) - not_fields
        self.assertEqual(named - set(header) - written_by_later_tickets, set())
        for old_name in ("`tags`", "`converter`", "`converter_settings`", "`printed_pages`"):
            self.assertNotIn(old_name, self.readme)

    def test_reading_says_whose_the_fields_of_the_header_are(self):
        # The user's decision of 5 December 2026: the tool's fields follow
        # Zotero, and a field the user adds is kept.
        reading = self.section("Reading")
        self.assertIn("The fields the tool writes follow Zotero.", reading)
        self.assertIn("change it in Zotero and run `mdcopy refresh`", reading)
        self.assertIn("A field you add to the header yourself is kept.", reading)

    def test_reading_names_the_margins_and_says_that_they_come_after_running_headers(self):
        reading = self.section("Reading")

        for field in ("margin_sides", "margin_top", "margin_bottom"):
            self.assertIn(f"`{field}`", reading)
        self.assertIn("in percent of the page", reading)
        # 0 at the top or the bottom must not read as "headers are kept".
        self.assertIn(
            "Running headers and footers are left out whatever the margins are", reading
        )

    def test_reading_says_that_the_physical_marker_counts_from_1(self):
        reading = self.section("Reading")

        self.assertIn("`{12}`", reading)
        self.assertIn("counted from 1", reading)

    def test_it_says_where_kept_pictures_are_and_how_each_picture_is_marked(self):
        folder = self.section("What this folder is")
        reading = self.section("Reading")

        self.assertIn("a subfolder named as the copy is, without `.md`", folder)
        self.assertIn("made again", folder)
        self.assertIn("A file you put in the subfolder yourself is left alone", folder)
        self.assertIn('"Picture on physical page 12"', reading)
        self.assertIn("`<!-- Picture on physical page 12: not kept -->`", reading)
        # An EPUB has no physical pages for the link or the comment to name.
        self.assertIn('the link\'s text is "Picture"', reading)
        self.assertIn("`<!-- Picture: not kept -->`", reading)

    def test_reading_shows_the_printed_marker_and_the_inferred_one(self):
        reading = self.section("Reading")

        self.assertIn("`<!-- Page: 170 -->`", reading)
        self.assertIn("`<!-- Page: 171 (inferred) -->`", reading)

    def test_citing_names_the_citation_key_and_the_link_back_to_zotero(self):
        citing = self.section("Citing")

        self.assertIn("`citation_key`", citing)
        self.assertIn("`zotero_link`", citing)

    def test_what_not_to_trust_has_every_line_the_spec_requires(self):
        not_to_trust = self.section("What not to trust")

        # Words that the spec, section H, requires of "What not to trust": the
        # engine's faults said once, by kind, each with what to do (the user,
        # 8 December 2026, ticket 21), then what the tool's own marks rest on.
        the_specs_lines = [
            ("converted, not clean", "nobody has proofread", "the engine's", "does not correct", "flag a word that looks wrong"),
            ("misread", "punctuation", "where a sentence ends"),
            ("A few words of a line may be missing", "running header", "missing from the body"),
            ("second set of page numbers", "original edition's in a translation", "mostly missing", "from the PDF"),
            ("previous owner's handwriting", "appear as a heading"),
            ("Heading levels", "not reliable", "landmarks", "Block quotations are not marked", "quoting someone else", "italics", "table whose rows pair unrelated entries", "page numbers may be misread", "by its heading", "page markers"),
            ("Words inside a picture", "are not read", "Display formulas are LaTeX", "garbled", "`mathematics_reading`"),
            ("large block", "kept in the body", "`warnings`"),
            ("wholly inside a margin", "left out of the body", "how many words were left out, and on which pages", "side note"),
            ("rests on the numbers rising with the pages", "plates, poems or exercises"),
            ("runaway repetition", "almost always invented", "really repeats", "link's address", "reproduced artwork", "gives the count", "inside a formula is not cut", "Short stray lines"),
        ]
        for line in the_specs_lines:
            for words in line:
                self.assertIn(words, not_to_trust)

    def test_what_not_to_trust_gives_no_figures_from_the_tools_tests(self):
        # The figures are in the spec, section E, and nowhere public
        # (the user, 8 December 2026, ticket 21).
        not_to_trust = self.section("What not to trust")

        for figure in ("3 of 17", "5 of 15", "75,000"):
            self.assertNotIn(figure, not_to_trust)

    def test_flags_names_each_flag(self):
        flags = self.section("Flags")

        for flag in ("stale", "orphaned", "hand-edited", "parentless", "file missing"):
            self.assertIn(f"`{flag}`", flags)

    def test_flags_says_that_they_are_as_the_last_refresh_found_them(self):
        self.assertIn("when `mdcopy refresh` was last run", self.section("Flags"))

    def test_it_carries_the_credit_the_links_and_the_licence_pointer_for_the_engine_and_its_models(self):
        credit = self.section("Credit and licence")

        self.assertIn("Datalab", credit)
        self.assertIn("https://github.com/datalab-to/marker", credit)
        self.assertIn("https://github.com/datalab-to/surya", credit)
        self.assertIn("https://github.com/datalab-to/surya/blob/v0.17.1/MODEL_LICENSE", credit)
        # The two clauses of the model licence that reach the converted text.
        self.assertIn("clause 7", credit)
        self.assertIn("clause 8", credit)

    def test_a_readme_that_was_deleted_or_changed_is_put_back_by_the_next_conversion(self):
        self.readme_file.unlink()
        self.mdcopy("convert", made_up.SALT_CITATION_KEY)
        self.assertEqual(self.readme_file.read_text(encoding="utf-8"), self.readme)

        self.readme_file.write_text("somebody's notes", encoding="utf-8")
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)
        self.assertEqual(self.readme_file.read_text(encoding="utf-8"), self.readme)

    def test_the_readme_is_not_taken_for_a_copy(self):
        self.assertEqual(
            [line["file"] for line in self.index()],
            ["Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA].md"],
        )
        self.assert_the_library_folder_holds_only_what_belongs_there()
