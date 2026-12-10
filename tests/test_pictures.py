"""Pictures: left out by default and kept when asked, and either way the copy shows where each one stood.

A passage is never to be taken as complete when a figure belongs to it
(spec section C, item 5, and section H). The stand-in engine returns a
picture as the seam says an engine does: its place in the page's body, and
its image only when pictures were asked for.
"""

from mdcopy.engine import PageResult, Picture, place_of_a_picture
from tests.standins import made_up_library as made_up
from tests.support import CommandTest, a_book_of

# A picture's image as the stand-in engine gives it. Not a real image: the
# tool saves what the engine gives, and never looks inside it.
CHART = b"the image of a chart"
ROSE = b"the image of a compass rose"


def a_page_with_a_picture(physical_page: int = 2) -> PageResult:
    return PageResult(
        physical_page=physical_page,
        body=f"The bay at low water.\n\n{place_of_a_picture(1)}\n\nThe channel runs north.",
        pictures=(Picture(1, CHART, "jpeg"),),
    )


class PictureTest(CommandTest):
    def convert(self, pages: list[PageResult], *options: str):
        self.engine.pages_by_pdf[made_up.FOG_PDF] = pages
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, *options)
        self.assertEqual(report.exit_code, 0, report.text)
        return self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))


class APictureLeftOut(PictureTest):
    def test_leaves_a_one_line_comment_at_its_place_that_names_the_physical_page(self):
        _, body = self.convert([PageResult(physical_page=1, body="Fog Bells"), a_page_with_a_picture(2)])

        self.assertIn(
            "The bay at low water.\n\n"
            "<!-- Picture on physical page 2: not kept -->\n\n"
            "The channel runs north.",
            body,
        )


class APictureKept(PictureTest):
    def test_is_saved_in_the_copys_own_subfolder_and_linked_at_its_place(self):
        _, body = self.convert(
            [PageResult(physical_page=1, body="Fog Bells"), a_page_with_a_picture(2)],
            "--keep-pictures",
            "all",
        )

        copy = self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        # The subfolder is named as the copy is, without ".md".
        subfolder = copy.with_suffix("")
        self.assertEqual((subfolder / "page-2-picture-1.jpeg").read_bytes(), CHART)
        self.assertIn(
            "The bay at low water.\n\n"
            f"![Picture on physical page 2](<{subfolder.name}/page-2-picture-1.jpeg>)\n\n"
            "The channel runs north.",
            body,
        )

    def test_in_a_page_batch_finished_in_an_earlier_run_it_is_still_kept(self):
        pages = a_book_of(251)
        pages[1] = a_page_with_a_picture(2)
        self.engine.pages_by_pdf[made_up.FOG_PDF] = pages
        # Ctrl+C in the second batch: the first, with the picture, is kept.
        self.engine.will_raise_on_page[made_up.FOG_PDF] = (150, KeyboardInterrupt())
        self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--keep-pictures", "all")
        del self.engine.will_raise_on_page[made_up.FOG_PDF]
        self.engine.asked.clear()

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--keep-pictures", "all")

        self.assertEqual(report.exit_code, 0, report.text)
        # The first batch, which holds page 2, was not read again.
        self.assertEqual(self.batches_asked_for(), [(101, 200), (201, 251)])
        subfolder = self.copy_of(made_up.FOG_ATTACHMENT_KEY).with_suffix("")
        self.assertEqual((subfolder / "page-2-picture-1.jpeg").read_bytes(), CHART)

    def test_from_the_setting(self):
        self.write_settings(
            library_folder=self.library_folder, zotero_address=self.zotero.address, keep_pictures="all"
        )

        header, body = self.convert([a_page_with_a_picture(1)])

        self.assertEqual(header["keep_pictures"], "all")
        self.assertIn("![Picture on physical page 1](<", body)


class PicturesOfACopyMadeAgain(PictureTest):
    def test_without_pictures_the_subfolder_goes(self):
        self.convert([a_page_with_a_picture(1)], "--keep-pictures", "all")
        subfolder = self.copy_of(made_up.FOG_ATTACHMENT_KEY).with_suffix("")
        self.assertTrue(subfolder.is_dir())

        _, body = self.convert([a_page_with_a_picture(1)], "--redo")

        self.assertFalse(subfolder.exists())
        self.assertIn("<!-- Picture on physical page 1: not kept -->", body)
        self.assert_the_library_folder_holds_only_what_belongs_there()

    def test_with_other_pictures_only_those_are_in_the_subfolder(self):
        self.convert([a_page_with_a_picture(1), PageResult(2, "")], "--keep-pictures", "all")

        self.convert(
            [PageResult(1, "The bay."), a_page_with_a_picture(2)], "--redo", "--keep-pictures", "all"
        )

        subfolder = self.copy_of(made_up.FOG_ATTACHMENT_KEY).with_suffix("")
        self.assertEqual([file.name for file in subfolder.iterdir()], ["page-2-picture-1.jpeg"])

    def test_a_file_the_user_put_in_the_subfolder_is_left_alone_and_so_is_the_subfolder(self):
        self.convert([a_page_with_a_picture(1)], "--keep-pictures", "all")
        subfolder = self.copy_of(made_up.FOG_ATTACHMENT_KEY).with_suffix("")
        (subfolder / "my sketch of the bay.png").write_bytes(b"the user's own")
        (subfolder / "picture-1.png").write_bytes(b"named as an EPUB's picture is")

        self.convert([a_page_with_a_picture(1)], "--redo")

        # Only the tool's own picture names go: a PDF picture's, and an EPUB picture's.
        self.assertEqual([file.name for file in subfolder.iterdir()], ["my sketch of the bay.png"])

    def test_a_copy_edited_while_the_run_is_going_keeps_its_pictures(self):
        self.convert([a_page_with_a_picture(1)], "--keep-pictures", "all")
        copy = self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        self.engine.pages_by_pdf[made_up.FOG_PDF] = [PageResult(1, "The bay.")]
        read_pages = self.engine.read_pages

        def read_pages_while_the_user_edits(pdf, physical_pages, report, how):
            copy.write_text(copy.read_text(encoding="utf-8") + "\nMy note.\n", encoding="utf-8")
            return read_pages(pdf, physical_pages, report, how)

        self.engine.read_pages = read_pages_while_the_user_edits

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")

        self.assertIn("Its Markdown copy was edited by hand during the run.", report.text)
        subfolder = copy.with_suffix("")
        self.assertEqual((subfolder / "page-1-picture-1.jpeg").read_bytes(), CHART)


class TwoPicturesOnAPage(PictureTest):
    def test_each_has_its_own_file_and_one_with_no_image_is_left_out(self):
        page = PageResult(
            physical_page=3,
            body=f"{place_of_a_picture(1)}\n\nA rose {place_of_a_picture(2)} and a chart "
            f"{place_of_a_picture(3)}.",
            pictures=(Picture(1, CHART, "jpeg"), Picture(2, ROSE, "png"), Picture(3)),
        )

        _, body = self.convert([PageResult(1, ""), PageResult(2, ""), page], "--keep-pictures", "all")

        subfolder = self.copy_of(made_up.FOG_ATTACHMENT_KEY).with_suffix("")
        self.assertEqual((subfolder / "page-3-picture-1.jpeg").read_bytes(), CHART)
        self.assertEqual((subfolder / "page-3-picture-2.png").read_bytes(), ROSE)
        self.assertIn(
            f"![Picture on physical page 3](<{subfolder.name}/page-3-picture-1.jpeg>)\n\n"
            f"A rose ![Picture on physical page 3](<{subfolder.name}/page-3-picture-2.png>) "
            "and a chart <!-- Picture on physical page 3: not kept -->.",
            body,
        )
