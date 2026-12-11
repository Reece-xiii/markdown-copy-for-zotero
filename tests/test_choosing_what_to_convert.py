"""`mdcopy convert` with a collection, a tag, or everything, and what it says before it starts."""

import os
from unittest import mock

from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class ConvertACollection(CommandTest):
    def test_a_collection_name_converts_what_is_in_it_and_in_its_subcollections(self):
        # "Coast" holds the pilot's handbook. "Signals" sits inside it and holds
        # the harbour lights; "Fog signals" sits inside that and holds the fog bells.
        self.mdcopy("convert", "--collection", "Coast")

        self.assertEqual(
            self.attachments_copied(),
            {
                made_up.PILOT_PDF_KEY,
                made_up.PILOT_SCAN_KEY,
                made_up.LIGHTS_ATTACHMENT_KEY,
                made_up.FOG_ATTACHMENT_KEY,
            },
        )


class ConvertListsWhatItWillDo(CommandTest):
    def test_the_files_to_convert_are_listed_before_the_first_is_converted(self):
        report = self.mdcopy("convert", "--collection", "Coast")

        # "File 1 of 5" is where the run itself begins. The fifth is the
        # pilot's handbook's EPUB, which the made-up library holds as a line
        # of text, so that it fails.
        listed, _, done = report.output.partition("File 1 of 5")
        self.assertIn("Will convert: 5 files\n", listed)
        self.assertIn(f"[{made_up.PILOT_EPUB_KEY}]\n", listed)
        for attachment_key in (
            made_up.PILOT_PDF_KEY,
            made_up.PILOT_SCAN_KEY,
            made_up.LIGHTS_ATTACHMENT_KEY,
            made_up.FOG_ATTACHMENT_KEY,
        ):
            # A copy is named without ".md", here as in every list.
            name = self.copy_of(attachment_key).stem
            self.assertIn(f"  {name}\n", listed)
            self.assertIn(name, done)
        self.assertNotIn(".md", report.text)
        self.assertIn("4 converted, 1 failed.\n", done)

    def test_one_item_by_its_citation_key_is_listed_too(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        listed, _, _ = report.output.partition("File 1 of 1")
        self.assertIn("Will convert: 1 file\n", listed)
        self.assertIn(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).stem, listed)

    def test_copies_that_are_already_there_are_counted_before_the_run_and_not_listed(self):
        self.mdcopy("convert", "--collection", "To read")

        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        listed, _, _ = report.output.partition("File 1 of 1")
        self.assertIn("Will convert: 1 file\n", listed)
        self.assertIn("Already converted: 1 file\n", listed)
        self.assertNotIn(self.copy_of(made_up.LIGHTS_ATTACHMENT_KEY).stem, listed)

    def test_an_epub_is_chosen_with_the_rest_and_converted_through_its_own_channel(self):
        # The made-up library's EPUB is a line of text, not an EPUB, so its
        # channel fails it and the rest are converted. (What becomes of a
        # real EPUB is in tests/test_epub_copies.py.)
        report = self.mdcopy("convert", "--collection", "Coast")

        self.assertIn(f"[{made_up.PILOT_EPUB_KEY}]\n", report.output.partition("File 1")[0])
        self.assertIn("The file is not an EPUB.\n", self.final_report(report))
        self.assertNotIn(made_up.PILOT_EPUB_KEY, self.attachments_copied())
        self.assertNotEqual(report.exit_code, 0)

    def test_a_file_that_is_not_where_zotero_says_does_not_stop_the_others(self):
        # The heron book's PDF is a linked file that has been moved away.
        self.in_zotero(made_up.HERON_ITEM_KEY)["collections"] = [made_up.TO_READ_COLLECTION_KEY]

        report = self.mdcopy("convert", "--collection", "To read")

        self.assertEqual(self.attachments_copied(), {made_up.LIGHTS_ATTACHMENT_KEY})
        # Counted before the run, and named once, with its reason, after it.
        before, _, after = report.output.partition("File 1 of 1")
        self.assertIn("Cannot be converted: 1 file\n", before)
        self.assertNotIn(made_up.HERON_ATTACHMENT_KEY, before)
        self.assertIn(
            "Cannot be converted: 1 file\n"
            f"  Quill - 2011 - Herons of the Estuary [{made_up.HERON_ATTACHMENT_KEY}]\n"
            "    The file is not where Zotero says it is:\n"
            f"    {self.zotero_files[made_up.HERON_ATTACHMENT_KEY]}\n"
            "\n"
            "1 converted, 1 cannot be converted.\n",
            after,
        )
        self.assertNotEqual(report.exit_code, 0)
        self.assertNotIn("Traceback", report.text)

    def test_when_everything_chosen_was_converted_the_command_succeeded(self):
        report = self.mdcopy("convert", "--collection", "To read")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(report.errors, "")


class ConvertACollectionWhoseNameOccursMoreThanOnce(CommandTest):
    # Two collections are called "Signals": one inside "Coast", one inside "Harbour".

    def test_the_matches_are_shown_with_their_paths_and_nothing_is_converted(self):
        report = self.mdcopy("convert", "--collection", "Signals")

        self.assertEqual(
            report.output,
            '2 collections are called "Signals":\n'
            "  1  Coast / Signals\n"
            "  2  Harbour / Signals\n"
            '  To skip this question next time: mdcopy convert --collection "Coast / Signals"\n'
            "\n"
            # What Enter gives stands in brackets, as in every question that asks for a value.
            "Which one, by its number? [none] \n"
            "Nothing was converted.\n",
        )
        self.assertEqual(self.copies(), [])
        self.assertNotIn("Traceback", report.text)

    def test_typing_the_number_of_a_match_converts_that_collection(self):
        # The number, and then Enter at the question before the run.
        report = self.mdcopy("convert", "--collection", "Signals", typed="2\n\n")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(self.attachments_copied(), {made_up.BUOY_ATTACHMENT_KEY})

    def test_pressing_enter_without_a_number_converts_nothing(self):
        report = self.mdcopy("convert", "--collection", "Signals", typed="\n")

        self.assertIn("Nothing was converted.", report.output)
        self.assertEqual(self.copies(), [])
        self.assertEqual(report.exit_code, 0, report.text)

    def test_an_answer_that_is_not_one_of_the_numbers_converts_nothing(self):
        for answer in ("3\n", "0\n", "Coast\n", "-1\n"):
            with self.subTest(typed=answer):
                report = self.mdcopy("convert", "--collection", "Signals", typed=answer)

                self.assertIn("Nothing was converted.", report.output)
                self.assertEqual(self.copies(), [])
                self.assertNotIn("Traceback", report.text)

    def test_giving_the_path_of_a_match_converts_that_collection_without_asking(self):
        report = self.mdcopy("convert", "--collection", "Coast / Signals")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertNotIn("are called", report.output)
        self.assertEqual(
            self.attachments_copied(),
            {made_up.LIGHTS_ATTACHMENT_KEY, made_up.FOG_ATTACHMENT_KEY},
        )

    def test_the_message_says_how_to_give_the_path(self):
        report = self.mdcopy("convert", "--collection", "Signals")

        self.assertIn('mdcopy convert --collection "Coast / Signals"', report.output)


class ACollectionAtTheTopWhoseNameOccursAgainLowerDown(CommandTest):
    # Its path is its bare name, so the path cannot say which "Signals" is meant.

    def setUp(self):
        super().setUp()
        to_read = next(
            collection
            for collection in self.zotero.collections
            if collection["key"] == made_up.TO_READ_COLLECTION_KEY
        )
        to_read["data"]["name"] = "Signals"

    def test_its_bare_name_still_asks_and_its_number_chooses_it(self):
        report = self.mdcopy("convert", "--collection", "Signals", typed="3\n\n")

        self.assertIn("  1  Coast / Signals\n  2  Harbour / Signals\n  3  Signals\n", report.output)
        self.assertEqual(self.attachments_copied(), {made_up.LIGHTS_ATTACHMENT_KEY})

    def test_the_message_never_offers_the_bare_name_as_a_path(self):
        report = self.mdcopy("convert", "--collection", "Signals")

        self.assertIn('mdcopy convert --collection "Coast / Signals"', report.output)
        self.assertNotIn('mdcopy convert --collection "Signals"', report.output)


class ConvertACollectionAsItIsTyped(CommandTest):
    def test_capital_letters_and_spaces_around_the_slash_do_not_count(self):
        self.mdcopy("convert", "--collection", "harbour/signals")

        self.assertEqual(self.attachments_copied(), {made_up.BUOY_ATTACHMENT_KEY})

    def test_a_name_no_collection_has_gives_a_plain_message_and_writes_nothing(self):
        report = self.mdcopy("convert", "--collection", "Lighthouses")

        self.assert_stopped_with_a_plain_message(
            report, 'No collection in Zotero is called "Lighthouses".'
        )

    def test_an_empty_name_is_refused_before_zotero_is_asked(self):
        report = self.mdcopy("convert", "--collection", " ")

        self.assert_stopped_with_a_plain_message(
            report,
            "No collection's name was given.\n"
            '  To convert a collection: mdcopy convert --collection "<name>"\n',
        )
        self.assert_zotero_was_not_asked()

    def test_a_collection_with_nothing_to_convert_in_it_gives_a_plain_message(self):
        self.in_zotero(made_up.LIGHTS_ITEM_KEY)["collections"] = []

        report = self.mdcopy("convert", "--collection", "To read")

        self.assert_stopped_with_a_plain_message(
            report, 'The collection "To read" holds no PDF or EPUB file.'
        )


class ConvertATag(CommandTest):
    def test_a_tag_converts_the_attachments_of_every_item_that_carries_it(self):
        # "tides" is carried by the pilot's handbook, which has two PDFs; by the
        # PDF of the buoy book, though not by the book; by a PDF with no parent
        # item; and by a note, which has nothing to convert.
        report = self.mdcopy("convert", "--tag", "tides")

        self.assertEqual(
            self.attachments_copied(),
            {
                made_up.PILOT_PDF_KEY,
                made_up.PILOT_SCAN_KEY,
                made_up.BUOY_ATTACHMENT_KEY,
                made_up.LOOSE_ATTACHMENT_KEY,
            },
        )
        # The fifth is the pilot's handbook's EPUB, which fails (it is not one).
        self.assertIn("Will convert: 5 files\n", report.output)
        self.assertNotIn("Traceback", report.text)

    def test_a_pdf_that_carries_the_tag_itself_is_described_by_the_item_it_belongs_to(self):
        self.mdcopy("convert", "--tag", "tides")

        header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        self.assertEqual(header["title"], "Buoys and Marks")
        self.assertEqual(header["citation_key"], made_up.BUOY_CITATION_KEY)
        self.assertEqual(header["zotero_item_key"], made_up.BUOY_ITEM_KEY)

    def test_a_tag_has_to_be_typed_as_it_is_in_zotero_capital_letters_included(self):
        report = self.mdcopy("convert", "--tag", "Tides")

        self.assert_stopped_with_a_plain_message(
            report,
            'Nothing with a PDF or EPUB in Zotero carries the tag "Tides".\n'
            "  A tag is typed exactly as it is in Zotero, capital letters included.\n",
        )

    def test_a_tag_is_one_tag_whatever_signs_are_in_it(self):
        # Zotero's own search reads a minus sign in front as "not this tag" and
        # two upright strokes as "or". The tool asks for the tag as it is typed.
        self.in_zotero(made_up.FOG_ITEM_KEY)["tags"] = [{"tag": "-tides"}]
        self.in_zotero(made_up.SALT_ITEM_KEY)["tags"] = [{"tag": "tides || lighthouses"}]

        self.mdcopy("convert", "--tag=-tides")
        self.assertEqual(self.attachments_copied(), {made_up.FOG_ATTACHMENT_KEY})

        self.mdcopy("convert", "--tag", "tides || lighthouses")
        self.assertEqual(
            self.attachments_copied(), {made_up.FOG_ATTACHMENT_KEY, made_up.SALT_ATTACHMENT_KEY}
        )

    def test_a_tag_that_begins_with_a_backslash_and_a_minus_sign_is_found(self):
        # Zotero's search drops such a backslash, so it cannot be asked for this tag.
        self.in_zotero(made_up.FOG_ITEM_KEY)["tags"] = [{"tag": "\\-tides"}]
        self.in_zotero(made_up.SALT_ITEM_KEY)["tags"] = [{"tag": "-tides"}]

        self.mdcopy("convert", "--tag", "\\-tides")

        self.assertEqual(self.attachments_copied(), {made_up.FOG_ATTACHMENT_KEY})

    def test_an_empty_tag_is_refused_before_zotero_is_asked(self):
        report = self.mdcopy("convert", "--tag", " ")

        self.assert_stopped_with_a_plain_message(
            report,
            "No tag was given.\n"
            '  To convert everything that carries a tag: mdcopy convert --tag "<tag>"\n',
        )
        self.assert_zotero_was_not_asked()


class ConvertEverything(CommandTest):
    # Everything can be days of work. The question before the run is the one
    # every run asks, but here it says so, and Enter alone means no.

    def test_everything_shows_the_number_of_files_and_asks_before_converting(self):
        report = self.mdcopy("convert", "--everything", typed="yes\n")

        # Nine files, of which the pilot's handbook's EPUB fails (it is not one).
        asked, _, done = report.output.partition("File 1 of 9")
        # A question answered yes or no ends "[y/N]" where Enter means no.
        self.assertTrue(
            asked.endswith(
                "\n"
                "That is everything in Zotero: 9 files to convert.\n"
                "Go on? [y/N] yes\n"
                "\n"
            ),
            asked,
        )
        # One question, not two.
        self.assertEqual(asked.count("Go on?"), 1)
        self.assertEqual(
            self.attachments_copied(),
            {
                made_up.ALMANAC_ATTACHMENT_KEY,
                made_up.SALT_ATTACHMENT_KEY,
                made_up.LIGHTS_ATTACHMENT_KEY,
                made_up.PILOT_PDF_KEY,
                made_up.PILOT_SCAN_KEY,
                made_up.FOG_ATTACHMENT_KEY,
                made_up.BUOY_ATTACHMENT_KEY,
                made_up.LOOSE_ATTACHMENT_KEY,
            },
        )
        self.assertIn("8 converted, 1 failed, 1 cannot be converted.\n", done)

    def test_declining_converts_nothing(self):
        for answer in ("no\n", "n\n", "N\n", "\n", "", "maybe\n"):
            with self.subTest(typed=answer):
                report = self.mdcopy("convert", "--everything", typed=answer)

                self.assertIn("Nothing was converted.", report.output)
                self.assertEqual(self.copies(), [])
                self.assertEqual(report.exit_code, 0, report.text)

    def test_declined_with_enter_it_shows_the_settings_as_after_an_n(self):
        report = self.mdcopy("convert", "--everything", typed="\n")

        self.assertTrue(
            report.output.endswith(
                "Go on? [y/N] \nNothing was converted.\n\n" + self.mdcopy("settings").output
            ),
            report.output,
        )

    def test_a_short_yes_in_any_letters_is_a_yes(self):
        for answer in ("y\n", "Y\n", "YES\n", " Yes \n"):
            with self.subTest(typed=answer):
                self.mdcopy("convert", "--everything", typed=answer)

                self.assertEqual(len(self.copies()), 8)

    def test_for_anything_less_enter_alone_means_yes(self):
        report = self.mdcopy("convert", "--collection", "To read", typed="\n")

        self.assertIn("\nGo on? [Y/n] \n", report.output)
        self.assertNotIn("That is everything", report.output)
        self.assertEqual(len(self.copies()), 1)

    def test_yes_given_beforehand_answers_for_everything_too(self):
        # For a run of the whole library that nobody watches.
        report = self.mdcopy("convert", "--everything", "--yes")

        self.assertNotIn("Go on?", report.output)
        self.assertNotIn("That is everything", report.output)
        self.assertEqual(len(self.copies()), 8)

    def test_everything_that_cannot_ask_stops_like_any_run(self):
        report = self.mdcopy("convert", "--everything", yes=False)

        self.assert_stopped_with_a_plain_message(
            report, "  To go on: run the same command with --yes\n"
        )

    def test_everything_names_every_file_it_would_convert_before_it_asks(self):
        report = self.mdcopy("convert", "--everything", typed="no\n")

        # The heron book's PDF has been moved away: it is counted, not named.
        for attachment_key in made_up.ATTACHMENTS_IN_SCOPE:
            if attachment_key != made_up.HERON_ATTACHMENT_KEY:
                self.assertIn(f"[{attachment_key}]", report.text)
        self.assertIn("Cannot be converted: 1 file\n", report.output)
        self.assertNotIn(made_up.HERON_ATTACHMENT_KEY, report.text)

    def test_it_says_that_it_is_reading_the_library_before_the_long_wait(self):
        # Zotero took 33 seconds over a real library; silence would look like a fault.
        report = self.mdcopy("convert", "--everything", typed="no\n")

        said_first, _, _ = report.output.partition("Will convert: ")
        self.assertEqual(said_first, "Reading the whole library from Zotero. About a minute.\n\n")

    def test_a_library_with_nothing_to_convert_gives_a_plain_message(self):
        self.zotero.items[:] = [
            item for item in self.zotero.items if item["data"]["itemType"] != "attachment"
        ]

        report = self.mdcopy("convert", "--everything", typed="yes\n")

        self.assert_stopped_with_a_plain_message(report, "Zotero has no PDF or EPUB file.")


class ConvertTakesAnyMixOfWaysOfChoosing(CommandTest):
    # Citation keys, --collection, --tag and --everything, in any mix; anything
    # chosen twice counts once (the user, 11 December 2026).

    def will_convert(self, report) -> list[str]:
        """The names of the files listed before the run."""
        _, _, listed = report.output.partition("Will convert: ")
        listed, _, _ = listed.partition("\n\n")
        return [line.strip() for line in listed.splitlines()[1:]]

    def test_several_citation_keys_convert_the_files_of_each(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, made_up.FOG_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            self.attachments_copied(), {made_up.ALMANAC_ATTACHMENT_KEY, made_up.FOG_ATTACHMENT_KEY}
        )
        self.assertTrue(report.output.startswith("Will convert: 2 files\n"), report.output)

    def test_a_key_typed_twice_counts_once(self):
        report = self.mdcopy(
            "convert", made_up.ALMANAC_CITATION_KEY, made_up.ALMANAC_CITATION_KEY
        )

        self.assertTrue(report.output.startswith("Will convert: 1 file\n"), report.output)
        self.assertEqual(len(self.engine.asked), 1)

    def test_a_file_chosen_by_its_key_and_by_its_collection_is_converted_once(self):
        # The fog book is in "Fog signals", inside "Coast / Signals".
        report = self.mdcopy(
            "convert", made_up.FOG_CITATION_KEY, "--collection", "Coast / Signals"
        )

        self.assertEqual(report.exit_code, 0, report.text)
        listed = self.will_convert(report)
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(sum(made_up.FOG_ATTACHMENT_KEY in name for name in listed), 1)
        self.assertEqual(len(self.engine.asked), len(listed))

    def test_keys_a_collection_and_a_tag_together_choose_what_each_would(self):
        apart = set()
        for arguments in (
            (made_up.ALMANAC_CITATION_KEY,),
            ("--collection", "Coast / Signals"),
            ("--tag", "tides"),
        ):
            self.mdcopy("convert", *arguments, "--retry-failures")
            apart |= self.attachments_copied()
            for copy in self.copies():
                copy.unlink()
        self.data_folder.joinpath("catalogue.sqlite").unlink()

        report = self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            "--collection",
            "Coast / Signals",
            "--tag",
            "tides",
            "--retry-failures",
        )

        self.assertEqual(self.attachments_copied(), apart)
        listed = self.will_convert(report)
        self.assertEqual(len(listed), len(set(listed)))

    def test_everything_with_anything_else_is_everything_and_asks_as_everything_does(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--everything", typed="\n")

        self.assertIn("That is everything in Zotero: ", report.output)
        self.assertIn("Go on? [y/N] \nNothing was converted.\n", report.output)
        self.assertEqual(self.engine.asked, [])

    def test_keys_not_found_or_with_no_file_are_each_named_and_nothing_is_converted(self):
        report = self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            "typo2020",
            made_up.FERRY_CITATION_KEY,
            typed="\n",
        )

        self.assertEqual(
            report.errors,
            'No item in Zotero has the citation key "typo2020".\n'
            f'The item "{made_up.FERRY_CITATION_KEY}" has no PDF or EPUB file.\n'
            "Nothing was converted.\n",
        )
        # No list, no question.
        self.assertEqual(report.output, "")
        self.assertEqual(report.exit_code, 1)
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.copies(), [])

    def test_a_key_not_found_stops_the_run_before_the_question_of_which_collection(self):
        report = self.mdcopy("convert", "typo2020", "--collection", "Signals", typed="1\n")

        self.assertNotIn("Which one", report.output)
        self.assertIn('No item in Zotero has the citation key "typo2020".\n', report.errors)

    def test_the_log_names_everything_that_was_chosen(self):
        self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            made_up.FOG_CITATION_KEY,
            "--collection",
            "To read",
            "--tag",
            "tides",
        )

        first_line = self.latest_log().read_text(encoding="utf-8").splitlines()[0]
        self.assertIn(
            f': convert, citation keys "{made_up.ALMANAC_CITATION_KEY}", '
            f'"{made_up.FOG_CITATION_KEY}", collection "To read", tag "tides", and ',
            first_line,
        )

    def test_an_option_has_to_be_typed_in_full(self):
        report = self.mdcopy("convert", "--e", typed="yes\n")

        self.assert_stopped_with_a_plain_message(
            report,
            "mdcopy convert: unrecognized arguments: --e\n"
            "  To see every option: mdcopy convert --help\n",
        )
        self.assert_zotero_was_not_asked()

    def test_the_help_for_convert_is_as_the_user_set_it(self):
        # The window decides where its lines break (the user, 11 December
        # 2026); this is a window of 120 characters.
        with mock.patch.dict(os.environ, {"COLUMNS": "120"}):
            report = self.mdcopy("convert", "--help")

        self.assertEqual(report.exit_code, 0)
        self.assertEqual(report.output, HELP_FOR_CONVERT)


# `mdcopy convert --help`, word for word, in a window of 120 characters.
HELP_FOR_CONVERT = """\
usage: mdcopy convert [-h] [--collection NAME] [--tag TAG] [--everything] [--yes] [--retry-failures] [--redo-stale]
                      [--redo] [--overwrite-hand-edited] [--mathematics-reading {off,on}] [--keep-pictures {off,on}]
                      [citation-key ...]

Convert the PDFs and EPUBs you choose: by citation key, collection, tag, or everything.

positional arguments:
  citation-key          one or more items, by citation key

options:
  -h, --help            show this help message and exit
  --collection NAME     a collection and the collections inside it, by name or path ("Coast / Signals")
  --tag TAG             everything that carries this tag, typed exactly as it is in Zotero
  --everything          every PDF and EPUB in Zotero
  --yes                 go on without asking
  --retry-failures      also try again the files that failed or were skipped in an earlier run
  --redo-stale          also convert again the Markdown copies whose file has changed in Zotero
  --redo                convert again every Markdown copy in what you chose
  --overwrite-hand-edited
                        with --redo or --redo-stale: also write over the Markdown copies edited by hand
  --mathematics-reading {off,on}
                        mathematics reading, for this run only
  --keep-pictures {off,on}
                        keep pictures, for this run only

examples:
  mdcopy convert marlowe1987
  mdcopy convert marlowe1987 nettle1999
  mdcopy convert --collection "Coast / Signals"
  mdcopy convert marlowe1987 --tag "to read"
  mdcopy convert --collection "Coast / Signals" --tag "to read"
    converts both in one run
    an item in both is converted once
"""


class AnItemWithSeveralAttachments(CommandTest):
    # The pilot's handbook has a stored PDF, a second PDF that is a linked
    # file, an EPUB, a web snapshot, a link to a web address and a note.

    def test_each_pdf_of_the_item_gives_a_copy_of_its_own(self):
        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assertEqual(
            self.attachments_copied(), {made_up.PILOT_PDF_KEY, made_up.PILOT_SCAN_KEY}
        )
        stored, stored_body = self.header_and_body(self.copy_of(made_up.PILOT_PDF_KEY))
        linked, linked_body = self.header_and_body(self.copy_of(made_up.PILOT_SCAN_KEY))
        for header in (stored, linked):
            self.assertEqual(header["citation_key"], made_up.PILOT_CITATION_KEY)
            self.assertEqual(header["zotero_item_key"], made_up.PILOT_ITEM_KEY)
        self.assertEqual(stored["source_file"], made_up.PILOT_PDF)
        self.assertEqual(linked["source_file"], made_up.PILOT_SCAN_PDF)
        self.assertIn("A pilot learns the bar before the chart.", stored_body)
        self.assertIn("Stamped: Saltmarsh Reading Room.", linked_body)

    def test_each_copy_has_its_own_line_in_the_index(self):
        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assertEqual(
            {line["zotero_attachment_key"] for line in self.index()},
            {made_up.PILOT_PDF_KEY, made_up.PILOT_SCAN_KEY},
        )

    def test_a_web_snapshot_a_web_link_and_a_note_are_left_out_without_a_word(self):
        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        for left_out in (
            made_up.PILOT_SNAPSHOT_KEY,
            made_up.PILOT_LINK_KEY,
            made_up.PILOT_NOTE_KEY,
        ):
            self.assertNotIn(left_out, report.text)
        self.assertNotIn("Traceback", report.text)

    def test_a_web_link_which_has_no_file_does_not_stop_the_run(self):
        # Zotero refuses to say where the file of a web link is. The tool
        # must not ask, or the refusal would stop everything.
        report = self.mdcopy("convert", "--everything", typed="yes\n")

        self.assertNotIn("refused the request", report.errors)
        self.assertIn("8 converted, ", self.final_report(report))

    def test_a_linked_epub_is_in_scope_as_a_stored_one_is(self):
        self.in_zotero(made_up.PILOT_EPUB_KEY)["linkMode"] = "linked_file"

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assertIn(f"[{made_up.PILOT_EPUB_KEY}]\n", report.output.partition("File 1")[0])

    def test_an_attachment_zotero_names_no_file_for_is_named_and_the_rest_converted(self):
        self.zotero.files[made_up.PILOT_SCAN_KEY] = None

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        self.assertEqual(self.attachments_copied(), {made_up.PILOT_PDF_KEY})
        self.assertIn(
            "Cannot be converted: 1 file\n"
            f"  Nettle - 1999 - The Pilot's Handbook [{made_up.PILOT_SCAN_KEY}]\n"
            "    Zotero names no file for it.\n",
            self.final_report(report),
        )
        self.assertNotIn("Traceback", report.text)

    def test_a_pdf_saved_from_the_web_is_in_scope(self):
        # Zotero keeps it the way it keeps a web snapshot, but it is a PDF.
        self.mdcopy("convert", made_up.SALT_CITATION_KEY)

        self.copy_of(made_up.SALT_ATTACHMENT_KEY)


class AnAttachmentWithNoParentItem(CommandTest):
    # A PDF dropped into Zotero by itself. It sits in the collection "Harbour".

    def test_it_is_converted_and_flagged_as_parentless(self):
        report = self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(report.exit_code, 0, report.text)
        header, body = self.header_and_body(self.copy_of(made_up.LOOSE_ATTACHMENT_KEY))
        self.assertEqual(header["flags"], ["parentless"])
        self.assertIn("High water at Saltmarsh", body)

    def test_the_flag_is_in_its_line_of_the_index_too(self):
        self.mdcopy("convert", "--collection", "Harbour")

        lines = {line["zotero_attachment_key"]: line for line in self.index()}
        self.assertEqual(lines[made_up.LOOSE_ATTACHMENT_KEY]["flags"], ["parentless"])
        self.assertEqual(lines[made_up.BUOY_ATTACHMENT_KEY]["flags"], [])

    def test_its_file_name_takes_its_own_title_and_unknown_as_author(self):
        # The title is "Tide Tables: A Loose Scan"; as for any work, the name
        # takes it up to the first colon.
        self.mdcopy("convert", "--collection", "Harbour")

        self.assertEqual(
            self.copy_of(made_up.LOOSE_ATTACHMENT_KEY).name,
            "Unknown - n.d. - Tide Tables [PDF2LOOS].md",
        )

    def test_its_header_says_what_the_attachment_says_of_itself_and_nothing_more(self):
        self.mdcopy("convert", "--collection", "Harbour")

        header, _ = self.header_and_body(self.copy_of(made_up.LOOSE_ATTACHMENT_KEY))
        self.assertEqual(header["title"], "Tide Tables: A Loose Scan")
        self.assertEqual(header["collections"], ["Harbour"])
        self.assertEqual(header["zotero_tags"], ["tides"])
        self.assertEqual(header["zotero_attachment_key"], "PDF2LOOS")
        self.assertEqual(header["source_file"], "scan0042.pdf")
        self.assertEqual(header["authors"], [])
        for field in ("year", "item_type", "publication", "citation_key", "zotero_item_key"):
            self.assertIsNone(header[field], field)

    def test_its_link_opens_the_attachment_in_zotero(self):
        self.mdcopy("convert", "--collection", "Harbour")

        header, _ = self.header_and_body(self.copy_of(made_up.LOOSE_ATTACHMENT_KEY))
        self.assertEqual(header["zotero_link"], "zotero://select/library/items/PDF2LOOS")

    def test_an_attachment_that_has_a_parent_item_is_not_flagged(self):
        self.mdcopy("convert", "--collection", "Harbour")

        header, _ = self.header_and_body(self.copy_of(made_up.BUOY_ATTACHMENT_KEY))
        self.assertEqual(header["flags"], [])
