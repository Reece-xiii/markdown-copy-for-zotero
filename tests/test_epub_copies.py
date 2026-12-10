"""An EPUB becomes a copy directly: no OCR, no engine, headings from its contents list.

Each test makes its own small EPUB (`tests/standins/epub_files.py`) and puts
it where Zotero says the pilot's handbook's EPUB is. The handbook's item also
has two PDFs, which the stand-in engine converts as usual.
"""

import zipfile

from tests.standins import made_up_library as made_up
from tests.standins.epub_files import nav_of, write_epub
from tests.support import CommandTest


class EpubTest(CommandTest):
    @property
    def epub_file(self):
        return self.zotero_files[made_up.PILOT_EPUB_KEY]

    def convert_the_epub(self, chapters, **contents_and_pages):
        """Make the handbook's EPUB from these chapters, convert the handbook, and give back the report."""
        write_epub(self.epub_file, chapters, **contents_and_pages)
        return self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

    def epub_copy(self) -> tuple[dict, str]:
        return self.header_and_body(self.copy_of(made_up.PILOT_EPUB_KEY))


class AnEpubGetsItsCopy(EpubTest):
    def test_an_epub_chosen_by_convert_gets_its_copy(self):
        report = self.convert_the_epub(
            [("one.xhtml", "<h1>The Pilot's Handbook</h1><p>Keep to the channel.</p>")],
            nav=nav_of('<li><a href="one.xhtml">The Pilot\'s Handbook</a></li>'),
        )

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertNotIn("cannot convert an EPUB", report.text)
        self.assertIn("3 converted.\n", self.final_report(report))
        header, body = self.epub_copy()
        self.assertIn("Keep to the channel.", body)
        self.assertEqual(header["source_format"], "epub")
        # The engine never saw it: an EPUB is read directly.
        self.assertNotIn(made_up.PILOT_EPUB, [asked.pdf.name for asked in self.engine.asked])

    def test_a_run_that_converts_only_epubs_does_not_ask_about_a_graphics_card(self):
        # The engine, which needs the graphics card, has no part in it.
        self.engine.graphics_card = None
        self.delete_from_zotero(made_up.PILOT_PDF_KEY)
        self.delete_from_zotero(made_up.PILOT_SCAN_KEY)

        report = self.convert_the_epub([("one.xhtml", "<p>Twice a day.</p>")])

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertNotIn("not using a graphics card", report.text)
        self.copy_of(made_up.PILOT_EPUB_KEY)

    def test_without_a_pdf_engine_a_run_of_epubs_only_goes_ahead(self):
        self.engine = None  # as when the PDF engine is not installed
        self.delete_from_zotero(made_up.PILOT_PDF_KEY)
        self.delete_from_zotero(made_up.PILOT_SCAN_KEY)

        report = self.convert_the_epub([("one.xhtml", "<p>Twice a day.</p>")])

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Twice a day.", self.epub_copy()[1])

    def test_without_a_pdf_engine_a_run_with_a_pdf_to_convert_stops_and_converts_nothing(self):
        self.engine = None

        report = self.convert_the_epub([("one.xhtml", "<p>Twice a day.</p>")])

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("is not installed", report.text)
        self.assertEqual(self.copies(), [])


class HeadingsFollowTheContentsList(EpubTest):
    def test_every_entry_becomes_a_heading_at_the_level_its_nesting_gives_it(self):
        # The book marks every title as a second-level heading; its contents
        # list says that the chapters sit inside a part.
        self.convert_the_epub(
            [
                ("part.xhtml", "<h2>Part One: Pilotage</h2>"),
                (
                    "one.xhtml",
                    '<h2 id="ch1">Leading Lights</h2><p>Line them up.</p>'
                    '<h2 id="ch2">Clearing Marks</h2><p>Keep them open.</p>',
                ),
            ],
            nav=nav_of(
                '<li><a href="part.xhtml">Part One: Pilotage</a><ol>'
                '<li><a href="one.xhtml#ch1">Leading Lights</a></li>'
                '<li><a href="one.xhtml#ch2">Clearing Marks</a></li>'
                "</ol></li>"
            ),
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Part One: Pilotage\n\n"
            "## Leading Lights\n\n"
            "Line them up.\n\n"
            "## Clearing Marks\n\n"
            "Keep them open.",
        )

    def test_a_heading_absent_from_the_contents_list_sits_one_level_below_its_entry(self):
        # The book marks its sections with first- and third-level headings;
        # only the chapters are in its contents list.
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    "<h1>Tides</h1><h1>Springs and Neaps</h1><p>Twice a month.</p>"
                    "<h3>Range</h3><p>It varies.</p>",
                ),
                ("two.xhtml", "<h1>Currents</h1><h4>Eddies</h4><p>Behind a point.</p>"),
            ],
            nav=nav_of(
                '<li><a href="one.xhtml">Tides</a></li>',
                '<li><a href="two.xhtml">Currents</a></li>',
            ),
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Tides\n\n"
            "## Springs and Neaps\n\n"
            "Twice a month.\n\n"
            "## Range\n\n"
            "It varies.\n\n"
            "# Currents\n\n"
            "## Eddies\n\n"
            "Behind a point.",
        )

    def test_a_title_the_book_marks_as_a_plain_paragraph_becomes_the_entrys_heading(self):
        # Many books mark a chapter's title only by its style. The words are
        # the same as the entry's, give or take punctuation and capitals.
        self.convert_the_epub(
            [("one.xhtml", '<p class="chapter-title">1 &#8212; Soundings</p><p>Use the lead.</p>')],
            nav=nav_of('<li><a href="one.xhtml">1. SOUNDINGS</a></li>'),
        )

        _, body = self.epub_copy()
        self.assertEqual(body.strip(), "# 1 — Soundings\n\nUse the lead.")

    def test_an_entry_whose_place_has_no_title_brings_its_own_words_as_the_heading(self):
        self.convert_the_epub(
            [
                ("one.xhtml", "<p>The first chapter has a title of its own.</p>"),
                ("two.xhtml", '<div id="anchorage"></div><p>Let go in sand.</p>'),
            ],
            nav=nav_of(
                '<li><a href="one.xhtml">Preface</a></li>',
                '<li><a href="two.xhtml#anchorage">Anchorage</a></li>',
            ),
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Preface\n\n"
            "The first chapter has a title of its own.\n\n"
            "# Anchorage\n\n"
            "Let go in sand.",
        )

    def test_an_epub_2_contents_list_gives_the_levels_too(self):
        # EPUB 2 keeps its contents list in a file of its own, the NCX, as
        # navigation points inside navigation points.
        self.convert_the_epub(
            [
                ("part.xhtml", "<h3>Part One</h3>"),
                ("one.xhtml", '<h3 id="c1">Leading Lights</h3><p>Line them up.</p>'),
            ],
            ncx=(
                "<navMap>"
                '<navPoint id="n1" playOrder="1"><navLabel><text>Part One</text></navLabel>'
                '<content src="part.xhtml"/>'
                '<navPoint id="n2" playOrder="2"><navLabel><text>Leading Lights</text></navLabel>'
                '<content src="one.xhtml#c1"/></navPoint>'
                "</navPoint>"
                "</navMap>"
            ),
        )

        _, body = self.epub_copy()
        self.assertEqual(body.strip(), "# Part One\n\n## Leading Lights\n\nLine them up.")

    def test_two_entries_at_one_place_take_the_two_headings_that_follow_it(self):
        self.convert_the_epub(
            [("one.xhtml", "<h1>Part One</h1><h2>Leading Lights</h2><p>Line them up.</p>")],
            nav=nav_of(
                '<li><a href="one.xhtml">Part One</a><ol>'
                '<li><a href="one.xhtml">Leading Lights</a></li></ol></li>'
            ),
        )

        _, body = self.epub_copy()
        self.assertEqual(body.strip(), "# Part One\n\n## Leading Lights\n\nLine them up.")

    def test_an_entry_whose_place_comes_after_some_text_is_a_heading_after_that_text(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<h1>Tides</h1><p>It varies.<a id="c2"/></p><h1>Currents</h1>'
                    '<div>Slack water.<h2 id="c3">Eddies</h2></div>',
                )
            ],
            nav=nav_of(
                '<li><a href="one.xhtml">Tides</a></li>',
                '<li><a href="one.xhtml#c2">Currents</a>'
                '<ol><li><a href="one.xhtml#c3">Eddies</a></li></ol></li>',
            ),
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Tides\n\nIt varies.\n\n# Currents\n\nSlack water.\n\n## Eddies",
        )



class AContentsListThatCannotBeUsed(EpubTest):
    CHAPTERS = [
        ("one.xhtml", "<h2>Tides</h2><h3>Range</h3><p>It varies.</p>"),
        ("two.xhtml", "<h2>Currents</h2><p>Behind a point.</p>"),
    ]
    OWN_HEADINGS = "## Tides\n\n### Range\n\nIt varies.\n\n## Currents\n\nBehind a point."
    WARNING = (
        "The EPUB has no contents list that could be used, so its headings are at the "
        "levels the book itself marks."
    )

    def test_a_book_without_a_contents_list_keeps_its_own_headings_and_is_flagged(self):
        self.convert_the_epub(self.CHAPTERS)

        header, body = self.epub_copy()
        self.assertEqual(body.strip(), self.OWN_HEADINGS)
        self.assertIn(self.WARNING, header["warnings"])

    def test_a_contents_list_none_of_whose_entries_is_in_the_book_counts_as_none(self):
        self.convert_the_epub(
            self.CHAPTERS,
            nav=nav_of(
                '<li><a href="missing.xhtml">Tides</a></li>',
                '<li><a href="two.xhtml#nowhere">Currents</a></li>',
            ),
        )

        header, body = self.epub_copy()
        self.assertEqual(body.strip(), self.OWN_HEADINGS)
        self.assertIn(self.WARNING, header["warnings"])

    def test_a_book_whose_contents_list_was_used_carries_no_such_warning(self):
        self.convert_the_epub(
            self.CHAPTERS, nav=nav_of('<li><a href="one.xhtml">Tides</a></li>')
        )

        header, _ = self.epub_copy()
        self.assertNotIn(self.WARNING, header["warnings"])

    def test_entries_that_point_to_nothing_in_the_book_are_counted_in_a_warning(self):
        self.convert_the_epub(
            self.CHAPTERS,
            nav=nav_of(
                '<li><a href="one.xhtml">Tides</a></li>',
                '<li><a href="cover.xhtml">Cover</a></li>',
                '<li><a href="two.xhtml#gone">Currents</a></li>',
            ),
        )

        header, body = self.epub_copy()
        self.assertIn(
            "2 entries of the EPUB's contents list point to places that are not in the book, "
            "so they are not headings.",
            header["warnings"],
        )
        self.assertNotIn("Cover", body)


class PrintPageMarkers(EpubTest):
    def test_page_breaks_marked_in_the_text_are_carried_through_as_printed_markers(self):
        # Three ways a book marks where a page of the print edition began.
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<h1>Tides</h1><p>The flood runs <span epub:type="pagebreak" id="p12" '
                    'title="12"/>for six hours.</p>'
                    '<p><span role="doc-pagebreak" aria-label="13"></span>The ebb follows.</p>'
                    '<div epub:type="pagebreak">xiv</div><p>Slack water.</p>',
                )
            ],
            nav=nav_of('<li><a href="one.xhtml">Tides</a></li>'),
        )

        header, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Tides\n\n"
            "The flood runs\n\n"
            "<!-- Page: 12 -->\n\n"
            "for six hours.\n\n"
            "<!-- Page: 13 -->\n\n"
            "The ebb follows.\n\n"
            "<!-- Page: xiv -->\n\n"
            "Slack water.",
        )
        self.assertEqual(header["printed_pages_read"], 3)
        self.assertEqual(header["printed_pages_inferred"], 0)

    def test_an_epub_copy_carries_no_physical_markers(self):
        self.convert_the_epub(
            [("one.xhtml", '<p>One.</p><span epub:type="pagebreak" title="2"/><p>Two.</p>')]
        )

        header, body = self.epub_copy()
        self.assertNotRegex(body, r"\{\d+\}")
        # An EPUB has no physical pages to count.
        self.assertIsNone(header["page_count"])
        self.assertIsNone(header["printed_pages_none"])

    CHAPTER_WITH_PLAIN_ANCHORS = (
        "one.xhtml",
        '<h1>Tides</h1><p>The flood runs <a id="pg7"/>for six hours.</p>'
        '<p id="pg8">The ebb follows.</p>',
    )

    def test_a_page_list_in_the_navigation_document_gives_the_printed_markers(self):
        self.convert_the_epub(
            [self.CHAPTER_WITH_PLAIN_ANCHORS],
            nav=nav_of('<li><a href="one.xhtml">Tides</a></li>')
            + '<nav epub:type="page-list" hidden=""><ol>'
            '<li><a href="one.xhtml#pg7">7</a></li><li><a href="one.xhtml#pg8">8</a></li>'
            "</ol></nav>",
        )

        header, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Tides\n\nThe flood runs\n\n<!-- Page: 7 -->\n\nfor six hours.\n\n"
            "<!-- Page: 8 -->\n\nThe ebb follows.",
        )
        self.assertEqual(header["printed_pages_read"], 2)

    def test_an_epub_2_page_list_gives_the_printed_markers(self):
        self.convert_the_epub(
            [self.CHAPTER_WITH_PLAIN_ANCHORS],
            ncx=(
                '<navMap><navPoint id="n1"><navLabel><text>Tides</text></navLabel>'
                '<content src="one.xhtml"/></navPoint></navMap>'
                "<pageList>"
                '<pageTarget id="t7" type="normal" value="7"><navLabel><text>7</text></navLabel>'
                '<content src="one.xhtml#pg7"/></pageTarget>'
                '<pageTarget id="t8" type="normal" value="8"><navLabel><text>8</text></navLabel>'
                '<content src="one.xhtml#pg8"/></pageTarget>'
                "</pageList>"
            ),
        )

        header, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Tides\n\nThe flood runs\n\n<!-- Page: 7 -->\n\nfor six hours.\n\n"
            "<!-- Page: 8 -->\n\nThe ebb follows.",
        )
        self.assertEqual(header["printed_pages_read"], 2)

    def test_the_absence_of_print_page_markers_is_recorded_in_the_header(self):
        self.convert_the_epub(
            [("one.xhtml", "<h1>Tides</h1><p>Twice a day.</p>")],
            nav=nav_of('<li><a href="one.xhtml">Tides</a></li>'),
        )

        header, body = self.epub_copy()
        self.assertNotIn("<!-- Page:", body)
        self.assertEqual(header["printed_pages_read"], 0)
        self.assertIn(
            "The EPUB records no page numbers of the print edition, so the copy has no "
            "printed markers: cite it by chapter and section.",
            header["warnings"],
        )

    def test_a_book_with_print_page_markers_carries_no_such_warning(self):
        self.convert_the_epub(
            [("one.xhtml", '<p>One.</p><span epub:type="pagebreak" title="2"/><p>Two.</p>')]
        )

        header, _ = self.epub_copy()
        self.assertFalse(
            [warning for warning in header["warnings"] if "page numbers" in warning],
            header["warnings"],
        )

    def test_a_page_list_entry_that_points_to_the_start_of_a_web_page_gives_a_marker_there(self):
        self.convert_the_epub(
            [
                ("one.xhtml", "<h1>Tides</h1><p>It varies.</p>"),
                ("two.xhtml", "<h1>Currents</h1><p>Behind a point.</p>"),
            ],
            nav=nav_of(
                '<li><a href="one.xhtml">Tides</a></li>',
                '<li><a href="two.xhtml">Currents</a></li>',
            )
            + '<nav epub:type="page-list"><ol>'
            '<li><a href="one.xhtml">1</a></li><li><a href="two.xhtml">2</a></li>'
            "</ol></nav>",
        )

        header, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "<!-- Page: 1 -->\n\n# Tides\n\nIt varies.\n\n"
            "<!-- Page: 2 -->\n\n# Currents\n\nBehind a point.",
        )
        self.assertEqual(header["printed_pages_read"], 2)

    def test_a_page_break_the_book_hides_still_gives_its_marker(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<h1>Tides</h1><p>The flood runs <span epub:type="pagebreak" title="12" '
                    'hidden="hidden"/>for six hours.</p>'
                    '<p>The ebb <span role="doc-pagebreak" hidden="">13</span>follows.</p>',
                )
            ]
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# Tides\n\nThe flood runs\n\n<!-- Page: 12 -->\n\nfor six hours.\n\n"
            "The ebb\n\n<!-- Page: 13 -->\n\nfollows.",
        )


    def test_a_page_that_begins_with_a_list_item_begins_before_it(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    "<ol><li>Blumer, H. (1969)</li>"
                    '<li><span epub:type="pagebreak" title="250"/>Bourdieu, P. (1984)</li></ol>',
                )
            ]
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(), "1. Blumer, H. (1969)\n\n<!-- Page: 250 -->\n\n2. Bourdieu, P. (1984)"
        )

    def test_a_page_that_begins_with_a_paragraph_begins_before_the_heading_its_entry_brings(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<p><span epub:type="pagebreak" title="iv"/>Copyright 2015.</p>',
                )
            ],
            nav=nav_of('<li><a href="one.xhtml">Copyright</a></li>'),
        )

        _, body = self.epub_copy()
        self.assertEqual(body.strip(), "<!-- Page: iv -->\n\n# Copyright\n\nCopyright 2015.")


class AnEpubThatCannotBeRead(EpubTest):
    def assert_failed_with(self, report, reason: str):
        """The EPUB failed with this reason, and the run went on to convert the handbook's two PDFs."""
        final_report = self.final_report(report)
        self.assertIn("2 converted, 1 failed.\n", final_report)
        self.assertIn(
            f"Failed: 1 file\n  Nettle - 1999 - The Pilot's Handbook [{made_up.PILOT_EPUB_KEY}]\n"
            f"    {reason}",
            final_report,
        )
        self.assertNotIn("Traceback", report.text)
        self.assertNotEqual(report.exit_code, 0)
        self.assertEqual(
            self.attachments_copied(), {made_up.PILOT_PDF_KEY, made_up.PILOT_SCAN_KEY}
        )

    def test_a_file_that_is_not_an_epub_is_recorded_as_failed_and_the_run_goes_on(self):
        # The made-up library's EPUB is a line of text.
        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assert_failed_with(report, "The file is not an EPUB.")
        status = self.mdcopy("status")
        self.assertIn("    The file is not an EPUB.\n", status.output)

    def test_a_failed_epub_is_tried_again_only_when_asked(self):
        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)
        write_epub(self.epub_file, [("one.xhtml", "<p>Mended.</p>")])

        again = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)
        self.assertIn("Failed in an earlier run: 1 file\n", again.output)
        retried = self.mdcopy("convert", made_up.PILOT_CITATION_KEY, "--retry-failures")

        self.assertEqual(retried.exit_code, 0, retried.text)
        self.copy_of(made_up.PILOT_EPUB_KEY)

    def test_an_archive_that_does_not_say_where_its_package_file_is(self):
        with zipfile.ZipFile(self.epub_file, "w") as archive:
            archive.writestr("mimetype", "application/epub+zip")
            archive.writestr("OEBPS/one.xhtml", "<p>Lost.</p>")

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assert_failed_with(
            report, "The EPUB is not complete: it has no META-INF/container.xml."
        )

    def test_a_part_the_package_file_names_that_is_not_in_the_archive(self):
        write_epub(self.epub_file, [("one.xhtml", "<p>Here.</p>")])
        with zipfile.ZipFile(self.epub_file) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        with zipfile.ZipFile(self.epub_file, "w") as archive:
            for name, content in parts.items():
                if name != "OEBPS/one.xhtml":
                    archive.writestr(name, content)

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assert_failed_with(report, "The EPUB is not complete: it has no OEBPS/one.xhtml.")

    def test_an_epub_whose_text_is_locked_by_drm(self):
        encryption = (
            '<?xml version="1.0"?>'
            '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
            'xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
            "<enc:EncryptedData><enc:CipherData>"
            '<enc:CipherReference URI="OEBPS/one.xhtml"/>'
            "</enc:CipherData></enc:EncryptedData></encryption>"
        )
        write_epub(
            self.epub_file,
            [("one.xhtml", "<p>Scrambled.</p>")],
            other_files={"META-INF/encryption.xml": encryption.encode()},
        )

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assert_failed_with(report, "The EPUB is copy-protected (DRM) and cannot be read.")

    def test_an_embedded_font_that_is_obscured_does_not_stop_the_book_being_read(self):
        # Publishers obscure the fonts they embed, and say so in the same file.
        encryption = (
            '<?xml version="1.0"?>'
            '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
            'xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
            "<enc:EncryptedData><enc:CipherData>"
            '<enc:CipherReference URI="OEBPS/fonts/serif.otf"/>'
            "</enc:CipherData></enc:EncryptedData></encryption>"
        )
        write_epub(
            self.epub_file,
            [("one.xhtml", "<p>Readable.</p>")],
            other_files={
                "META-INF/encryption.xml": encryption.encode(),
                "OEBPS/fonts/serif.otf": b"not really a font",
            },
        )

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Readable.", self.epub_copy()[1])


class WhereAPictureStood(EpubTest):
    def test_each_picture_leaves_a_one_line_comment_at_its_place(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<div class="ornament"><img src="flourish.png" alt="a flourish"/></div>'
                    "<h1>Charts</h1>"
                    '<p>See the chart <img src="rose.png" alt=""/> of the bay.</p>'
                    '<svg xmlns="http://www.w3.org/2000/svg"><image href="bay.jpg"/>'
                    "<text>Bay</text></svg>",
                )
            ],
            nav=nav_of('<li><a href="one.xhtml">Charts</a></li>'),
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "<!-- Picture: not kept -->\n\n"
            "# Charts\n\n"
            "See the chart <!-- Picture: not kept --> of the bay.\n\n"
            "<!-- Picture: not kept -->",
        )


class PicturesKeptFromAnEpub(EpubTest):
    def test_each_is_saved_in_the_copys_subfolder_and_linked_at_its_place(self):
        self.write_settings(
            library_folder=self.library_folder, zotero_address=self.zotero.address, keep_pictures="all"
        )
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<div class="ornament"><img src="images/flourish.png" alt="a flourish"/></div>'
                    "<h1>Charts</h1>"
                    '<p>See the chart <img src="images/rose.png" alt=""/> of the bay.</p>'
                    '<p><img src="images/flourish.png"/></p>'
                    '<div><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
                    '<image xlink:href="images/bay.jpg"/></svg></div>'
                    '<div><svg xmlns="http://www.w3.org/2000/svg"><text>A drawing</text></svg></div>'
                    '<p><img src="images/not-in-the-book.png"/></p>',
                )
            ],
            nav=nav_of('<li><a href="one.xhtml">Charts</a></li>'),
            other_files={
                "OEBPS/images/flourish.png": b"a flourish",
                "OEBPS/images/rose.png": b"a compass rose",
                "OEBPS/images/bay.jpg": b"the bay",
            },
        )

        _, body = self.epub_copy()
        subfolder = self.copy_of(made_up.PILOT_EPUB_KEY).with_suffix("")
        folder = subfolder.name
        self.assertEqual(
            body.strip(),
            f"![Picture](<{folder}/picture-1.png>)\n\n"
            "# Charts\n\n"
            f"See the chart ![Picture](<{folder}/picture-2.png>) of the bay.\n\n"
            # The same picture again is the same file.
            f"![Picture](<{folder}/picture-1.png>)\n\n"
            # A drawing that shows a picture of the book's is that picture.
            f"![Picture](<{folder}/picture-3.jpg>)\n\n"
            # A drawing of its own, and a picture the book does not hold, are not kept.
            "<!-- Picture: not kept -->\n\n"
            "<!-- Picture: not kept -->",
        )
        self.assertEqual(
            {file.name: file.read_bytes() for file in subfolder.iterdir()},
            {"picture-1.png": b"a flourish", "picture-2.png": b"a compass rose", "picture-3.jpg": b"the bay"},
        )


class TheTextAsMarkdown(EpubTest):
    def body_of(self, chapter_body: str) -> str:
        self.convert_the_epub([("one.xhtml", chapter_body)])
        return self.epub_copy()[1].strip()

    def test_italics_bold_and_note_numbers(self):
        body = self.body_of(
            "<p>The <i>Pilot </i>is <em>not</em> a <b>chart</b>"
            '<a epub:type="noteref" href="#n1"><sup>1</sup></a>, nor <strong> a <i>log</i></strong>.</p>'
        )

        self.assertEqual(
            body, "The *Pilot* is *not* a **chart**<sup>1</sup>, nor **a *log***."
        )

    def test_characters_that_markdown_would_take_for_markup_are_escaped(self):
        body = self.body_of(
            "<p># 3 is not a heading, and *this* is not in italics.</p>"
            "<p>1. Nor is this a list, nor &lt;b&gt; a tag; snake_case stays a word.</p>"
            "<p>&gt; Nor this a quotation.</p>"
        )

        self.assertEqual(
            body,
            "\\# 3 is not a heading, and \\*this\\* is not in italics.\n\n"
            "1\\. Nor is this a list, nor \\<b> a tag; snake\\_case stays a word.\n\n"
            "\\> Nor this a quotation.",
        )

    def test_lists_nested_lists_and_numbered_lists(self):
        body = self.body_of(
            "<ul><li>Lead line<ul><li>sounding</li><li>armed with tallow</li></ul></li>"
            "<li><p>Log line</p><p>with its knots.</p></li></ul>"
            '<ol start="3"><li>Compass</li><li>Chart</li></ol>'
        )

        self.assertEqual(
            body,
            "- Lead line\n"
            "  - sounding\n"
            "  - armed with tallow\n"
            "- Log line\n\n"
            "  with its knots.\n\n"
            "3. Compass\n"
            "4. Chart",
        )

    def test_a_block_quotation_and_lines_broken_by_the_book(self):
        body = self.body_of(
            "<blockquote><p>Red sky at night,<br/>sailor's delight.</p></blockquote>"
            "<p>So the saying goes.</p>"
        )

        self.assertEqual(
            # A line the book breaks ends with two spaces: a line break in Markdown.
            body, "> Red sky at night,  \n> sailor's delight.\n\nSo the saying goes."
        )

    def test_a_table_becomes_a_markdown_table(self):
        body = self.body_of(
            "<p>The tides at the bar:</p>"
            "<table><thead><tr><th>Day</th><th>High <i>water</i></th></tr></thead>"
            "<tbody><tr><td>Monday</td><td>06:12<br/>18:40</td></tr>"
            "<tr><td>Tuesday | late</td></tr></tbody></table>"
        )

        self.assertEqual(
            body,
            "The tides at the bar:\n\n"
            "| Day | High *water* |\n"
            "| --- | --- |\n"
            "| Monday | 06:12 18:40 |\n"
            "| Tuesday \\| late |",
        )

    def test_a_page_break_inside_italics_a_heading_or_a_table_comes_after_it(self):
        # Cut there, the italics or the heading would be broken in two, and a
        # table would lose its shape.
        body = self.body_of(
            '<h1>Long <span epub:type="pagebreak" title="5"/>Tides</h1>'
            '<p>The <i>spring <span epub:type="pagebreak" title="6"/>tide</i> came.</p>'
            '<table><tr><td>High <span epub:type="pagebreak" title="7"/>water</td></tr></table>'
        )

        self.assertEqual(
            body,
            "# Long Tides\n\n<!-- Page: 5 -->\n\n"
            "The *spring tide*\n\n<!-- Page: 6 -->\n\ncame.\n\n"
            "| High water |\n| --- |\n\n<!-- Page: 7 -->",
        )

    def test_what_the_book_marks_as_hidden_is_not_in_the_copy(self):
        body = self.body_of(
            '<p>Shown.</p><nav epub:type="page-list" hidden=""><ol><li>1</li></ol></nav>'
            '<p hidden="hidden">Not shown.</p>'
        )

        self.assertEqual(body, "Shown.")

    def test_a_page_with_a_byte_order_mark_or_in_utf_16_is_read_without_the_mark(self):
        for encoding in ("utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                write_epub(self.epub_file, [("one.xhtml", "<p>Café at the quay.</p>")], encoding=encoding)
                self.mdcopy("convert", made_up.PILOT_CITATION_KEY, "--redo")

                self.assertEqual(self.epub_copy()[1].strip(), "Café at the quay.")

    def test_a_line_broken_inside_italics_keeps_its_marks_on_that_line(self):
        body = self.body_of("<p><i>Line one<br/></i>after it.</p>")

        self.assertEqual(body, "*Line one*  \nafter it.")


    def test_a_table_that_gives_its_column_widths_keeps_its_head_line(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    '<table><colgroup><col width="20%"/><col width="80%"/></colgroup>'
                    "<tr><td>Figure 1.1</td><td>Texts</td></tr>"
                    "<tr><td>Figure 5.1</td><td>Dimensions</td></tr></table>",
                )
            ]
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "| Figure 1.1 | Texts |\n| --- | --- |\n| Figure 5.1 | Dimensions |",
        )


class TablesUsedForLayout(EpubTest):
    def test_a_table_that_holds_another_table_has_its_cells_written_as_paragraphs(self):
        # As a web page made into an EPUB lays out its text: in tables
        # inside a table, with empty cells for spacing.
        self.convert_the_epub(
            [
                (
                    "page_80.xhtml",
                    "<table><tr><td><table><tr><td>Page 80</td></tr></table>"
                    "<table><tr><td></td><td>The first paragraph.</td><td></td></tr>"
                    "<tr><td colspan=\"3\"></td></tr></table>"
                    "<table><tr><td>The <i>second</i> paragraph.</td></tr></table>"
                    "</td></tr></table>",
                )
            ],
            nav=nav_of('<li><a href="page_80.xhtml">page_80</a></li>'),
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "# page\\_80\n\nPage 80\n\nThe first paragraph.\n\nThe *second* paragraph.",
        )

    def test_a_table_whose_cells_hold_paragraphs_has_them_written_as_paragraphs(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    "<table><tr><td><p>Tides</p></td><td><p>run twice a day.</p>"
                    "<p>Currents follow.</p></td></tr></table>",
                )
            ]
        )

        _, body = self.epub_copy()
        self.assertEqual(body.strip(), "Tides\n\nrun twice a day.\n\nCurrents follow.")

    def test_a_table_with_one_paragraph_in_each_cell_stays_a_table(self):
        # As a publisher sets a real table: each cell's text in a paragraph of its own.
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    "<table><tr><td><p>Figure 1.1</p></td><td><p>Texts</p></td></tr>"
                    "<tr><td><p>Figure 5.1</p></td><td><p>Dimensions</p></td></tr></table>",
                )
            ]
        )

        _, body = self.epub_copy()
        self.assertEqual(
            body.strip(),
            "| Figure 1.1 | Texts |\n| --- | --- |\n| Figure 5.1 | Dimensions |",
        )

    def test_a_table_whose_cell_holds_only_a_plain_table_is_used_for_layout(self):
        self.convert_the_epub(
            [
                (
                    "one.xhtml",
                    "<table><tr><td><table><tr><td>Page 12</td></tr>"
                    "<tr><td>The first paragraph.</td></tr></table></td></tr></table>",
                )
            ]
        )

        _, body = self.epub_copy()
        self.assertEqual(body.strip(), "Page 12\n\nThe first paragraph.")


class TheHeaderOfAnEpubCopy(EpubTest):
    def test_it_says_how_the_copy_was_made_with_no_engine_and_only_the_setting_that_applies(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            mathematics_reading="on",
            low_video_memory="on",
            keep_pictures="all",
        )
        self.convert_the_epub([("one.xhtml", "<p>Twice a day.</p>")])

        header, _ = self.epub_copy()
        self.assertEqual(header["source_file"], made_up.PILOT_EPUB)
        self.assertEqual(header["source_format"], "epub")
        self.assertRegex(header["converter_tool"], r"^mdcopy \S+$")
        # Read by the tool itself: no engine, and none of the engine's settings.
        for field in (
            "converter_engine",
            "reading_mode",
            "mathematics_reading",
            "page_batch_size",
            "low_video_memory",
            "margin_sides",
            "margin_top",
            "margin_bottom",
            "pages_read_from_image",
            "pages_read_from_pdf_text",
        ):
            self.assertIsNone(header[field], field)
        self.assertEqual(header["keep_pictures"], "all")
        line = next(
            line for line in self.index() if line["zotero_attachment_key"] == made_up.PILOT_EPUB_KEY
        )
        self.assertIsNone(line["converter_engine"])


class AnEpubCopyLaterOn(EpubTest):
    def test_refresh_and_status_take_an_epub_copy_as_it_is(self):
        # Its header has fields with no value, which a PDF copy's has not.
        self.convert_the_epub([("one.xhtml", "<p>Twice a day.</p>")])
        copy = self.copy_of(made_up.PILOT_EPUB_KEY)
        before = copy.read_bytes()

        refreshed = self.mdcopy("refresh")
        status = self.mdcopy("status")

        self.assertEqual(refreshed.exit_code, 0, refreshed.text)
        self.assertEqual(copy.read_bytes(), before)
        self.assertEqual(status.exit_code, 0, status.text)
        self.assertNotIn("hand-edited", status.text.lower())
