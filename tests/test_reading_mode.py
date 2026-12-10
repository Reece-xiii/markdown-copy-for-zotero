"""The two reading modes, "Forced OCR on" and "Balanced mode" (the user, 8 December 2026; spec section C).

Forced OCR on, the default, reads every page from its image. In Balanced mode
the engine decides page by page whether a page's words come from the PDF's own
text or from the image. Wherever Balanced mode is named its line goes with it,
and every copy of a PDF says how many of its pages were read each way, by the
engine's own record of each page.
"""

from mdcopy.engine import FROM_IMAGE, FROM_PDF_TEXT, PageResult
from tests.standins import made_up_library as made_up
from tests.standins.epub_files import write_epub
from tests.support import CommandTest

THE_LINE = (
    "The engine decides page by page. Where it judges the PDF's own text usable, the words come "
    "from that text; every other page is read from the image."
)


class TheSetting(CommandTest):
    def test_it_is_listed_at_its_default_with_the_two_values_it_can_be(self):
        report = self.mdcopy("settings")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn(
            "reading_mode            forced OCR on   forced OCR on, balanced mode\n", report.output
        )

    def test_asked_about_it_says_its_values_and_the_line_that_explains_balanced_mode(self):
        report = self.mdcopy("settings", "reading_mode")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("reading_mode = forced OCR on\n", report.output)
        self.assertIn("  Can be: forced OCR on, balanced mode. Default: forced OCR on.\n", report.output)
        # The explanation is broken into lines that fit a window.
        self.assertIn(THE_LINE, " ".join(report.output.split()))

    def test_the_line_of_mathematics_reading_says_which_pages_it_acts_on(self):
        report = self.mdcopy("settings", "mathematics_reading")

        self.assertIn(
            "It acts on pages read from the image; in balanced mode, a page whose words come from "
            "the PDF's own text is not affected.",
            " ".join(report.output.split()),
        )

    def test_it_can_be_changed_to_balanced_mode_and_back(self):
        for value in ("balanced mode", "forced OCR on"):
            with self.subTest(value=value):
                report = self.mdcopy("settings", "reading_mode", value)

                self.assertEqual(report.exit_code, 0, report.text)
                self.assertIn(
                    f"reading_mode = {value}\n", self.settings_file.read_text(encoding="utf-8")
                )

    def test_capital_letters_do_not_count(self):
        for typed, written in (("Balanced Mode", "balanced mode"), ("Forced ocr ON", "forced OCR on")):
            with self.subTest(typed=typed):
                self.mdcopy("settings", "reading_mode", typed)

                self.assertIn(
                    f"reading_mode = {written}\n", self.settings_file.read_text(encoding="utf-8")
                )

    def test_a_value_it_does_not_understand_is_refused_with_the_values_allowed(self):
        before = self.settings_file.read_bytes()
        for value in ("read from image", "balanced", "use pdf text"):
            with self.subTest(value=value):
                report = self.mdcopy("settings", "reading_mode", value)

                self.assertNotEqual(report.exit_code, 0)
                self.assertIn(f'reading_mode cannot be "{value}"', report.errors)
                self.assertIn("forced OCR on, balanced mode", report.errors)
                self.assertEqual(self.settings_file.read_bytes(), before)

    def test_the_help_of_settings_names_both_modes_and_how_to_type_a_value_with_spaces(self):
        report = self.mdcopy("settings", "--help")

        self.assertIn('mdcopy settings reading_mode "balanced mode"', report.output)
        self.assertIn('"forced OCR on"', report.output)


class HowTheEngineIsToldToRead(CommandTest):
    def header_of_the_almanac(self) -> dict:
        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        return header

    def test_by_default_forced_ocr_is_on(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual([asked.how.reading_mode for asked in self.engine.asked], ["forced OCR on"])
        self.assertEqual(self.header_of_the_almanac()["reading_mode"], "forced OCR on")

    def test_with_balanced_mode_set_the_engine_is_told_so_and_the_header_carries_the_line(self):
        self.mdcopy("settings", "reading_mode", "balanced mode")

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual([asked.how.reading_mode for asked in self.engine.asked], ["balanced mode"])
        self.assertEqual(self.header_of_the_almanac()["reading_mode"], f"balanced mode. {THE_LINE}")

    def test_an_old_copys_header_is_left_as_it_is_by_refresh(self):
        # Copies made before 8 December 2026 say "read from image"; nothing rewrites that.
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        copy = self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)
        copy.write_text(
            copy.read_text(encoding="utf-8").replace(
                'reading_mode: "forced OCR on"', 'reading_mode: "read from image"'
            ),
            encoding="utf-8",
        )

        self.mdcopy("refresh")

        self.assertIn('reading_mode: "read from image"', copy.read_text(encoding="utf-8"))


class HowManyPagesWereReadEachWay(CommandTest):
    def test_the_header_and_the_index_count_the_pages_by_the_engines_record_of_each(self):
        self.engine.pages_by_pdf[made_up.ALMANAC_PDF] = [
            PageResult(physical_page=1, body="Scanned.", read_from=FROM_IMAGE),
            PageResult(physical_page=2, body="Typeset.", read_from=FROM_PDF_TEXT),
            PageResult(physical_page=3, body="Typeset.", read_from=FROM_PDF_TEXT),
        ]
        self.mdcopy("settings", "reading_mode", "balanced mode")

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["pages_read_from_image"], 1)
        self.assertEqual(header["pages_read_from_pdf_text"], 2)
        (line,) = self.index()
        self.assertEqual(line["pages_read_from_image"], 1)
        self.assertEqual(line["pages_read_from_pdf_text"], 2)

    def test_a_copy_made_with_forced_ocr_on_counts_every_page_as_read_from_the_image(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["pages_read_from_image"], header["page_count"])
        self.assertEqual(header["pages_read_from_pdf_text"], 0)

    def test_a_copy_of_an_epub_has_no_count_of_either(self):
        write_epub(self.zotero_files[made_up.PILOT_EPUB_KEY], [("one.xhtml", "<p>Twice a day.</p>")])

        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        header, _ = self.header_and_body(self.copy_of(made_up.PILOT_EPUB_KEY))
        self.assertIsNone(header["pages_read_from_image"])
        self.assertIsNone(header["pages_read_from_pdf_text"])


class TheFolderReadme(CommandTest):
    def test_it_names_both_modes_with_balanced_modes_line_and_the_two_counts(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        readme = (self.library_folder / "_README.md").read_text(encoding="utf-8")
        self.assertIn("`forced OCR on`", readme)
        self.assertIn("`balanced mode`", readme)
        self.assertIn(THE_LINE, readme)
        self.assertIn("`pages_read_from_image`", readme)
        self.assertIn("`pages_read_from_pdf_text`", readme)
        for gone in ("read from image", "scans are still read from the image", "failed its test"):
            self.assertNotIn(gone, readme)
