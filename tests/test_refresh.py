"""`mdcopy refresh` brings the copies' headers, the index and the flags up to date with Zotero.

It never converts and never renames. The tool's own fields follow Zotero; a
field the user added to a header is kept; the body is never touched.
"""

from mdcopy.engine import EngineFailure
from tests.standins import made_up_library as made_up
from tests.standins.obsidian import as_obsidian_writes_it
from tests.support import CommandTest

FOG_LABEL = "Brine - 2001 - Fog Bells [PDF6FOGB]"
LIGHTS_LABEL = "Okafor and Lindqvist - 2014 - Harbour Lights [PDF4LGHT]"


class RefreshTest(CommandTest):
    # "Coast / Signals" holds two PDFs: the fog bells and the harbour lights.

    def setUp(self):
        super().setUp()
        self.mdcopy("convert", "--collection", "Coast / Signals")
        self.engine.asked.clear()

    def header_of(self, attachment_key: str) -> dict:
        return self.header_and_body(self.copy_of(attachment_key))[0]

    def line_in_the_index(self, attachment_key: str) -> dict:
        return next(
            line for line in self.index() if line["zotero_attachment_key"] == attachment_key
        )

    def files_as_they_are(self) -> dict:
        """Every file in the library folder: its bytes, and the moment it was last written."""
        return {
            file.name: (file.read_bytes(), file.stat().st_mtime_ns)
            for file in self.library_folder.iterdir()
        }


class AfterAChangeInZotero(RefreshTest):
    def test_a_corrected_title_reaches_the_header_and_the_index(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        report = self.mdcopy("refresh")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["title"], "Fog Bells and Fog Horns")
        self.assertEqual(
            self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["title"], "Fog Bells and Fog Horns"
        )

    def test_a_changed_author_tag_and_collection_reach_them_too(self):
        fog = self.in_zotero(made_up.FOG_ITEM_KEY)
        fog["creators"] = [made_up.creator("Bo", "Brine"), made_up.creator("Cy", "Shoal")]
        fog["tags"] = [{"tag": "bells"}]
        fog["collections"] = [made_up.TO_READ_COLLECTION_KEY]

        self.mdcopy("refresh")

        for fields in (
            self.header_of(made_up.FOG_ATTACHMENT_KEY),
            self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY),
        ):
            self.assertEqual(fields["authors"], ["Brine, Bo", "Shoal, Cy"])
            self.assertEqual(fields["zotero_tags"], ["bells"])
            self.assertEqual(fields["collections"], ["To read"])

    def test_the_file_name_does_not_change_and_nothing_is_converted(self):
        names = [copy.name for copy in self.copies()]
        _, body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        fog = self.in_zotero(made_up.FOG_ITEM_KEY)
        fog["title"] = "Horns"
        fog["creators"] = [made_up.creator("Cy", "Shoal")]
        fog["date"] = "2019"

        self.mdcopy("refresh")

        self.assertEqual([copy.name for copy in self.copies()], names)
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))[1], body)

    def test_what_the_conversion_recorded_stays_as_it_was(self):
        before = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        after = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(list(after), list(before))
        for name in after:
            if name != "title":
                self.assertEqual(after[name], before[name], name)

    def test_it_reports_which_copy_was_rewritten_and_what_changed(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"
        self.in_zotero(made_up.FOG_ITEM_KEY)["tags"] = [{"tag": "bells"}]

        report = self.mdcopy("refresh")

        self.assertIn(
            f"Updated from Zotero: 1 Markdown copy\n  {FOG_LABEL}\n    Changed: title, zotero_tags\n",
            report.output,
        )
        self.assertIn("Up to date with Zotero: 1 Markdown copy\n", report.output)

    def test_a_copy_whose_item_did_not_change_is_not_written_again(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"
        lights = self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY)
        as_it_was = (lights.read_bytes(), lights.stat().st_mtime_ns)

        self.mdcopy("refresh")

        self.assertEqual((lights.read_bytes(), lights.stat().st_mtime_ns), as_it_was)

    def test_with_nothing_changed_in_zotero_nothing_in_the_folder_is_written(self):
        before = self.files_as_they_are()

        report = self.mdcopy("refresh")

        self.assertEqual(self.files_as_they_are(), before)
        self.assertIn("Up to date with Zotero: 2 Markdown copies\n", report.output)


class HowRefreshFindsWhatChanged(RefreshTest):
    def test_a_version_number_that_alone_differs_rewrites_nothing(self):
        # The number is one Zotero installation's own. On a second computer
        # that shares the folder, every item has another number.
        for item in self.zotero.items:
            item["version"] = item["data"]["version"] = 9000
        before = self.files_as_they_are()

        self.mdcopy("refresh")

        self.assertEqual(self.files_as_they_are(), before)

    def test_a_changed_item_is_found_though_its_version_number_is_the_same(self):
        # The fields are read afresh each time; nothing goes by the number.
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        header = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(header["title"], "Fog Bells and Fog Horns")
        self.assertEqual(header["zotero_version"], 41)

    def test_a_header_that_is_rewritten_takes_the_number_zotero_gives_now(self):
        fog = next(item for item in self.zotero.items if item["key"] == made_up.FOG_ITEM_KEY)
        fog["version"] = fog["data"]["version"] = 58
        fog["data"]["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["zotero_version"], 58)

    def test_a_renamed_collection_reaches_every_copy_whose_item_is_in_it(self):
        # Renaming a collection does not raise the version number of an item
        # in it. "Signals" sits inside "Coast" and holds the harbour lights;
        # "Fog signals" sits inside "Signals" and holds the fog bells.
        signals = next(
            collection
            for collection in self.zotero.collections
            if collection["key"] == made_up.SIGNALS_COLLECTION_KEY
        )
        signals["data"]["name"] = "Beacons"

        self.mdcopy("refresh")

        for fields in (
            self.header_of(made_up.LIGHTS_ATTACHMENT_KEY),
            self.line_in_the_index(made_up.LIGHTS_ATTACHMENT_KEY),
        ):
            self.assertEqual(fields["collections"], ["Coast / Beacons", "To read"])
        for fields in (
            self.header_of(made_up.FOG_ATTACHMENT_KEY),
            self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY),
        ):
            self.assertEqual(fields["collections"], ["Coast / Beacons / Fog signals"])

    def test_it_reads_from_zotero_and_never_writes_to_it(self):
        self.zotero.requests.clear()

        self.mdcopy("refresh")

        self.assertTrue(self.zotero.requests)
        self.assertEqual({method for method, _ in self.zotero.requests}, {"GET"})


class WhenRefreshCannotStart(CommandTest):
    def test_with_zotero_closed_it_stops_with_a_plain_message(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        before = self.copy_of(made_up.FOG_ATTACHMENT_KEY).read_bytes()
        self.zotero.stop()

        report = self.mdcopy("refresh")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("Zotero does not answer", report.errors)
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(self.copy_of(made_up.FOG_ATTACHMENT_KEY).read_bytes(), before)

    def test_without_a_library_folder_set_it_stops_with_a_plain_message(self):
        self.write_settings(zotero_address=self.zotero.address)

        report = self.mdcopy("refresh")

        self.assert_stopped_with_a_plain_message(report, "The library folder is not set")

    def test_it_needs_no_engine(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"
        self.engine = None

        report = self.mdcopy("refresh")

        self.assertEqual(report.exit_code, 0, report.text)

    def test_the_help_lists_the_refresh_command(self):
        self.assertIn("refresh", self.mdcopy("--help").output)


class WhoseTheFieldsOfAHeaderAre(RefreshTest):
    # The tool owns the fields it writes, not the whole header (spec SQ-35).
    # Here the user has edited the fog bells' properties in Obsidian, which
    # writes the whole header out again in its own layout.

    THE_USERS_OWN = (
        "reading status: half way\n"
        "rating: 4\n"
        "done: true\n"
        "related:\n"
        '  - "[[Tide Tables]]"\n'
        "tags:\n"
        "  - sea marks"
    )
    AS_READ_BACK = {
        "reading status": "half way",
        "rating": 4,
        "done": True,
        "related": ["[[Tide Tables]]"],
        "tags": ["sea marks"],
    }

    def setUp(self):
        super().setUp()
        self.as_the_tool_wrote_it = self.header_of(made_up.FOG_ATTACHMENT_KEY)

    def lay_out_as_obsidian_does(self, header: dict, more_lines: str = "") -> None:
        """Put the header of the fog bells' copy in Obsidian's layout, and leave its body as it is."""
        lines = as_obsidian_writes_it(header) + ("\n" + more_lines if more_lines else "")
        self.rewrite_the_header(made_up.FOG_ATTACHMENT_KEY, lines)

    def test_a_field_the_user_added_is_kept_after_the_tools_own(self):
        self.lay_out_as_obsidian_does(self.as_the_tool_wrote_it, self.THE_USERS_OWN)
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        header = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(header["title"], "Fog Bells and Fog Horns")
        self.assertEqual(list(header)[: len(self.as_the_tool_wrote_it)], list(self.as_the_tool_wrote_it))
        self.assertEqual(
            {name: header[name] for name in list(header)[len(self.as_the_tool_wrote_it) :]},
            self.AS_READ_BACK,
        )

    def test_it_is_kept_in_the_copys_line_of_the_index_too(self):
        self.lay_out_as_obsidian_does(self.as_the_tool_wrote_it, self.THE_USERS_OWN)
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        line = self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(line["title"], "Fog Bells and Fog Horns")
        for name, value in self.AS_READ_BACK.items():
            self.assertEqual(line[name], value)

    def test_a_header_in_obsidians_layout_that_says_what_zotero_says_is_not_rewritten(self):
        self.lay_out_as_obsidian_does(self.as_the_tool_wrote_it, self.THE_USERS_OWN)
        as_obsidian_left_it = self.copy_of(made_up.FOG_ATTACHMENT_KEY).read_bytes()

        report = self.mdcopy("refresh")

        self.assertEqual(self.copy_of(made_up.FOG_ATTACHMENT_KEY).read_bytes(), as_obsidian_left_it)
        self.assertIn("Up to date with Zotero: 2 Markdown copies\n", report.output)

    def test_for_the_tools_own_fields_zotero_wins(self):
        # A title changed in the copy, in Obsidian for example, is put back.
        changed_in_obsidian = dict(self.as_the_tool_wrote_it, title="Fog Bells, My Favourite")
        self.lay_out_as_obsidian_does(changed_in_obsidian)

        report = self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["title"], "Fog Bells")
        self.assertEqual(self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["title"], "Fog Bells")
        self.assertIn(f"  {FOG_LABEL}\n    Changed: title\n", report.output)

    def test_one_of_the_tools_fields_that_was_taken_out_is_put_back(self):
        without_its_title = dict(self.as_the_tool_wrote_it)
        del without_its_title["title"]
        self.lay_out_as_obsidian_does(without_its_title)

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY), self.as_the_tool_wrote_it)

    def test_where_a_field_the_user_added_has_the_name_of_one_of_the_tools_the_tools_value_wins(self):
        # As when the user added a field of their own called `abstract` to a
        # copy made before the tool wrote one.
        without_its_abstract = dict(self.as_the_tool_wrote_it)
        del without_its_abstract["abstract"]
        self.in_zotero(made_up.FOG_ITEM_KEY)["abstractNote"] = "On the bells rung in fog."
        self.lay_out_as_obsidian_does(without_its_abstract, "abstract: my own summary")

        self.mdcopy("refresh")

        header = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(header["abstract"], "On the bells rung in fog.")
        self.assertEqual(list(header), list(self.as_the_tool_wrote_it))

    def test_a_header_the_tool_cannot_read_is_left_alone_and_named(self):
        # A field with named values inside it is one the reader does not read.
        self.lay_out_as_obsidian_does(self.as_the_tool_wrote_it, "review:\n  stars: 4")
        as_the_user_left_it = self.copy_of(made_up.FOG_ATTACHMENT_KEY).read_bytes()
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        report = self.mdcopy("refresh")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.copy_of(made_up.FOG_ATTACHMENT_KEY).read_bytes(), as_the_user_left_it)
        self.assertIn(
            f"Header cannot be read, left alone: 1 Markdown copy\n  {FOG_LABEL}\n", report.output
        )


class ACopyEditedByHand(RefreshTest):
    def setUp(self):
        super().setUp()
        self.copy = self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        text = self.copy.read_text(encoding="utf-8")
        self.assertIn("A bell is rung", text)
        # The user corrects the body, and writes the file the Windows way.
        self.copy.write_bytes(
            text.replace("A bell is rung", "A bell is tolled").replace("\n", "\r\n").encode("utf-8")
        )

    def the_body(self) -> bytes:
        return self.copy.read_bytes().partition(b"\n---\r\n")[2] or self.copy.read_bytes().partition(
            b"\n---\n"
        )[2]

    def test_refresh_rewrites_its_header_and_leaves_its_body_exactly_as_the_user_left_it(self):
        as_the_user_left_it = self.the_body()
        self.assertIn(b"A bell is tolled", as_the_user_left_it)
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["title"], "Fog Bells and Fog Horns")
        self.assertEqual(self.the_body(), as_the_user_left_it)

    def test_it_is_flagged_hand_edited_in_its_header_and_in_the_index(self):
        report = self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["hand-edited"])
        self.assertEqual(
            self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["flags"], ["hand-edited"]
        )
        self.assertIn(f"  {FOG_LABEL}\n    Changed: flags (now hand-edited)\n", report.output)

    def test_it_is_still_known_as_hand_edited_after_its_header_was_rewritten(self):
        self.mdcopy("refresh")
        # Without the catalogue, the copy itself has to say so: its header
        # still holds the fingerprint of the body as the tool wrote it.
        (self.data_folder / "catalogue.sqlite").unlink()

        report = self.mdcopy("status")

        self.assertIn(
            f"Hand-edited (never written over unasked): 1 Markdown copy\n  {FOG_LABEL}\n",
            report.output,
        )

    def test_a_second_refresh_writes_nothing(self):
        self.mdcopy("refresh")
        before = self.files_as_they_are()

        self.mdcopy("refresh")

        self.assertEqual(self.files_as_they_are(), before)

    def test_once_the_body_is_as_the_tool_wrote_it_again_the_flag_goes(self):
        self.mdcopy("refresh")
        self.copy.write_bytes(self.copy.read_bytes().replace(b"A bell is tolled", b"A bell is rung"))

        report = self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], [])
        self.assertIn("Changed: flags (no longer hand-edited)\n", report.output)


class ASourceFileThatWasReplaced(RefreshTest):
    def replace_the_file_in_zotero(self) -> None:
        # Zotero keeps a checksum of a stored file; a new file has a new one.
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"] = "f" * 32

    def test_the_copy_is_flagged_stale_in_its_header_and_in_the_index(self):
        self.replace_the_file_in_zotero()

        report = self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["stale"])
        self.assertEqual(self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["flags"], ["stale"])
        self.assertEqual(self.header_of(made_up.LIGHTS_ATTACHMENT_KEY)["flags"], [])
        self.assertIn(f"  {FOG_LABEL}\n    Changed: flags (now stale)\n", report.output)

    def test_the_header_still_says_which_file_the_copy_was_made_from(self):
        fingerprint = self.header_of(made_up.FOG_ATTACHMENT_KEY)["source_fingerprint"]
        self.replace_the_file_in_zotero()

        self.mdcopy("refresh")

        self.assertEqual(
            self.header_of(made_up.FOG_ATTACHMENT_KEY)["source_fingerprint"], fingerprint
        )

    def test_refresh_says_how_a_stale_copy_is_converted_again(self):
        self.replace_the_file_in_zotero()

        report = self.mdcopy("refresh")

        self.assertIn("--redo-stale", report.output)
        self.assertEqual(self.engine.asked, [])

    def test_with_the_old_file_back_the_flag_is_cleared(self):
        self.replace_the_file_in_zotero()
        self.mdcopy("refresh")
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"] = "0123456789abcdef0123456789abcdef"

        report = self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], [])
        self.assertIn("Changed: flags (no longer stale)\n", report.output)

    def test_a_linked_file_is_judged_by_a_checksum_the_tool_works_out(self):
        # Zotero keeps no checksum of a linked file.
        del self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"]
        self.copy_of(made_up.FOG_ATTACHMENT_KEY).unlink()
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        self.mdcopy("refresh")
        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], [])

        self.zotero_files[made_up.FOG_ATTACHMENT_KEY].write_bytes(b"%PDF-1.4\n% another edition\n")
        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["stale"])


class AnItemThatIsGoneFromZotero(RefreshTest):
    def test_deleted_in_zotero_its_copy_stays_and_is_flagged_orphaned(self):
        as_it_was = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        self.delete_from_zotero(made_up.FOG_ITEM_KEY)

        report = self.mdcopy("refresh")

        header, body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))
        self.assertEqual(header["flags"], ["orphaned"])
        self.assertEqual(self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["flags"], ["orphaned"])
        self.assertEqual(body, as_it_was[1])
        self.assertIn(f"  {FOG_LABEL}\n    Changed: flags (now orphaned)\n", report.output)

    def test_an_orphaned_copy_keeps_what_its_header_said_of_the_work(self):
        before = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.delete_from_zotero(made_up.FOG_ITEM_KEY)

        self.mdcopy("refresh")

        after = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(dict(after, flags=[]), before)

    def test_an_item_in_zoteros_bin_counts_as_gone(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["deleted"] = True

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["orphaned"])

    def test_so_does_an_attachment_that_is_in_the_bin_by_itself(self):
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["deleted"] = True

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["orphaned"])

    def test_what_is_in_the_bin_counts_as_gone_even_if_zoteros_lists_still_hold_it(self):
        # That Zotero's lists leave the bin out was read in its source, not
        # seen. The tool also goes by the mark Zotero puts on what is in the
        # bin, so it is right either way: for a work in the bin, and for an
        # attachment that is in the bin by itself.
        self.zotero.lists_leave_the_bin_out = False
        self.in_zotero(made_up.FOG_ITEM_KEY)["deleted"] = True
        self.in_zotero(made_up.LIGHTS_ATTACHMENT_KEY)["deleted"] = True

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["orphaned"])
        self.assertEqual(self.header_of(made_up.LIGHTS_ATTACHMENT_KEY)["flags"], ["orphaned"])

    def test_convert_leaves_an_orphaned_copy_as_it_is(self):
        self.delete_from_zotero(made_up.FOG_ITEM_KEY)
        self.mdcopy("refresh")
        before = self.files_as_they_are()

        report = self.mdcopy("convert", "--everything", "--redo-stale", typed="yes\n")

        self.assertNotIn(made_up.FOG_PDF, [asked.pdf.name for asked in self.engine.asked])
        after = self.files_as_they_are()
        fog = self.copy_of(made_up.FOG_ATTACHMENT_KEY).name
        self.assertEqual(after[fog], before[fog])
        self.assertEqual(self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["flags"], ["orphaned"])
        self.assertNotIn(FOG_LABEL, report.text)

    def test_restoring_the_item_clears_the_flag_at_the_next_refresh(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["deleted"] = True
        self.mdcopy("refresh")
        del self.in_zotero(made_up.FOG_ITEM_KEY)["deleted"]
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells, Restored"

        report = self.mdcopy("refresh")

        header = self.header_of(made_up.FOG_ATTACHMENT_KEY)
        self.assertEqual(header["flags"], [])
        self.assertEqual(header["title"], "Fog Bells, Restored")
        self.assertIn("Changed: title, flags (no longer orphaned)\n", report.output)

    def test_convert_does_not_choose_an_item_that_is_in_the_bin(self):
        self.in_zotero(made_up.ALMANAC_ITEM_KEY)["deleted"] = True

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("No item in Zotero has the citation key", report.errors)
        self.assertEqual(self.engine.asked, [])


class AnAttachmentWhoseFileIsNotWhereZoteroSays(RefreshTest):
    def test_its_copy_is_flagged_as_file_missing(self):
        self.zotero_files[made_up.FOG_ATTACHMENT_KEY].unlink()

        report = self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["file missing"])
        self.assertEqual(
            self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["flags"], ["file missing"]
        )
        self.assertIn("Changed: flags (now file missing)\n", report.output)

    def test_once_the_file_is_back_the_flag_is_cleared(self):
        file = self.zotero_files[made_up.FOG_ATTACHMENT_KEY]
        contents = file.read_bytes()
        file.unlink()
        self.mdcopy("refresh")
        file.write_bytes(contents)

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], [])

    def test_a_linked_file_that_was_moved_away_is_not_called_stale_for_that(self):
        # With no file and no checksum of Zotero's there is no telling
        # whether the source has changed.
        del self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"]
        self.copy_of(made_up.FOG_ATTACHMENT_KEY).unlink()
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        self.zotero_files[made_up.FOG_ATTACHMENT_KEY].unlink()

        self.mdcopy("refresh")

        self.assertEqual(self.header_of(made_up.FOG_ATTACHMENT_KEY)["flags"], ["file missing"])


class AParentlessCopy(CommandTest):
    def test_refresh_keeps_its_flag_and_leaves_it_as_it_is(self):
        self.mdcopy("convert", "--collection", "Harbour")
        loose = self.copy_of(made_up.LOOSE_ATTACHMENT_KEY)
        as_it_was = loose.read_bytes()

        self.mdcopy("refresh")

        self.assertEqual(loose.read_bytes(), as_it_was)
        self.assertEqual(self.header_and_body(loose)[0]["flags"], ["parentless"])


class StatusAfterARefresh(RefreshTest):
    def test_it_lists_the_stale_the_orphaned_and_the_hand_edited_copies(self):
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"] = "f" * 32
        self.delete_from_zotero(made_up.LIGHTS_ITEM_KEY)
        fog = self.copy_of(made_up.FOG_ATTACHMENT_KEY)
        fog.write_bytes(fog.read_bytes().replace(b"A bell is rung", b"A bell is tolled"))
        self.mdcopy("refresh")
        self.zotero.stop()  # `status` works with Zotero closed

        report = self.mdcopy("status")

        self.assertIn(
            f"Stale (the file has changed in Zotero): 1 Markdown copy\n  {FOG_LABEL}\n"
            f"Orphaned (no longer in Zotero): 1 Markdown copy\n  {LIGHTS_LABEL}\n"
            f"Hand-edited (never written over unasked): 1 Markdown copy\n  {FOG_LABEL}\n"
            "\n",
            report.output,
        )

    def test_it_lists_a_copy_whose_file_is_missing(self):
        self.zotero_files[made_up.FOG_ATTACHMENT_KEY].unlink()
        self.mdcopy("refresh")

        report = self.mdcopy("status")

        self.assertIn(f"File missing (not where Zotero says it is): 1 Markdown copy\n  {FOG_LABEL}\n", report.output)

    def test_it_says_how_many_files_had_no_copy_when_zotero_was_last_read(self):
        # The made-up library has ten PDFs and EPUBs; two have a copy.
        self.mdcopy("refresh")

        report = self.mdcopy("status")

        self.assertIn(
            "\nLast mdcopy refresh: 2027-03-14, when 8 files in Zotero had no Markdown copy.\n",
            report.output,
        )

    def test_refresh_itself_says_how_many_files_have_no_copy(self):
        report = self.mdcopy("refresh")

        self.assertIn("In Zotero with no Markdown copy yet: 8 files\n", report.output)

    def test_before_the_first_refresh_it_says_that_zotero_has_not_been_read(self):
        report = self.mdcopy("status")

        self.assertTrue(
            report.output.endswith("\nNo mdcopy refresh recorded yet.\n  To update the Markdown copies from Zotero: mdcopy refresh\n"),
            report.output,
        )
        for flag in ("Stale", "Orphaned", "File missing"):
            self.assertNotIn(flag, report.output)

    def test_flags_written_on_another_computer_are_shown_once_the_copies_are_adopted(self):
        self.in_zotero(made_up.FOG_ATTACHMENT_KEY)["md5"] = "f" * 32
        self.mdcopy("refresh")
        (self.data_folder / "catalogue.sqlite").unlink()

        report = self.mdcopy("status")

        self.assertIn(f"Stale (the file has changed in Zotero): 1 Markdown copy\n  {FOG_LABEL}\n", report.output)

    def test_status_after_a_refresh_changes_nothing_in_the_library_folder(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"
        self.mdcopy("refresh")
        before = self.files_as_they_are()

        self.mdcopy("status")
        self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(self.files_as_they_are(), before)


class WhatElseRefreshKeepsRight(RefreshTest):
    def test_an_awkward_header_that_obsidian_laid_out_is_not_rewritten_for_its_layout(self):
        # The harbour lights have an abstract of several lines, two authors,
        # tags and two collections: everything Obsidian lays out its own way.
        copy = self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY)
        header = self.header_of(made_up.LIGHTS_ATTACHMENT_KEY)
        self.rewrite_the_header(made_up.LIGHTS_ATTACHMENT_KEY, as_obsidian_writes_it(header))
        as_obsidian_left_it = copy.read_bytes()

        report = self.mdcopy("refresh")

        self.assertEqual(copy.read_bytes(), as_obsidian_left_it)
        self.assertIn("Up to date with Zotero: 2 Markdown copies\n", report.output)

    def test_it_puts_the_folder_readme_back(self):
        readme = self.library_folder / "_README.md"
        as_the_tool_wrote_it = readme.read_bytes()
        readme.unlink()

        self.mdcopy("refresh")

        self.assertEqual(readme.read_bytes(), as_the_tool_wrote_it)

    def test_it_adopts_copies_the_catalogue_has_no_note_of_and_gives_them_their_lines(self):
        (self.data_folder / "catalogue.sqlite").unlink()
        self.index_file.unlink()
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        report = self.mdcopy("refresh")

        self.assertIn("Taken in from the library folder: 2 Markdown copies\n", report.output)
        self.assertEqual(
            [line["file"] for line in self.index()], [copy.name for copy in self.copies()]
        )
        self.assertEqual(
            self.line_in_the_index(made_up.FOG_ATTACHMENT_KEY)["title"], "Fog Bells and Fog Horns"
        )

    def test_it_leaves_nothing_in_the_library_folder_that_does_not_belong_there(self):
        self.in_zotero(made_up.FOG_ITEM_KEY)["title"] = "Fog Bells and Fog Horns"

        self.mdcopy("refresh")

        self.assert_the_library_folder_holds_only_what_belongs_there()


class AFileThatFailed(CommandTest):
    def test_refresh_leaves_it_as_failed_with_its_reason(self):
        # "Harbour" holds the buoy book, which fails, and the loose scan.
        self.engine.will_raise[made_up.BUOY_PDF] = EngineFailure("The engine ran out of memory.")
        self.mdcopy("convert", "--collection", "Harbour")
        failed = (
            "Failed: 1 file\n"
            f"  Sedge - 2016 - Buoys and Marks [{made_up.BUOY_ATTACHMENT_KEY}]\n"
            "    The engine ran out of memory.\n"
        )
        self.assertIn(failed, self.mdcopy("status").output)
        self.engine.asked.clear()

        self.mdcopy("refresh")

        self.assertIn(failed, self.mdcopy("status").output)
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.attachments_copied(), {made_up.LOOSE_ATTACHMENT_KEY})


class RefreshBeforeAnythingWasConverted(CommandTest):
    def test_it_makes_no_library_folder_and_says_how_many_files_have_no_copy(self):
        report = self.mdcopy("refresh")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertFalse(self.library_folder.exists())
        self.assertIn("Nothing is converted yet.\n", report.output)
        self.assertIn("In Zotero with no Markdown copy yet: 10 files\n", report.output)

    def test_a_library_folder_that_has_been_moved_away_stops_it(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)
        self.library_folder.rename(self.temp / "moved away")

        report = self.mdcopy("refresh")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("The library folder is not there", report.errors)
        self.assertFalse(self.library_folder.exists())
