"""A copy's file name: `Author - Year - Title [ATTACHMENTKEY].md`, fixed at first conversion.

Each test changes the first book in the stand-in Zotero the way a user would
change it in Zotero, converts it, and reads the name of the file that landed
in the library folder.
"""

from tests.standins import made_up_library as made_up
from tests.standins.made_up_library import creator
from tests.support import CommandTest


class TheFileNameOfACopy(CommandTest):
    def setUp(self):
        super().setUp()
        self.book = self.in_zotero(made_up.ALMANAC_ITEM_KEY)

    def name_of_the_copy(self) -> str:
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.assertEqual(report.exit_code, 0, report.text)
        return self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).name

    # -- author ------------------------------------------------------------

    def test_the_name_is_the_authors_family_name_the_year_the_title_and_the_key(self):
        # The book's title is "The Tidewater Almanac: Notes on a Made-up Coast?".
        # With no short title, the name takes the title up to its first colon.
        self.assertEqual(
            self.name_of_the_copy(), "Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_two_authors_are_joined_by_and(self):
        self.book["creators"] = [creator("Ada", "Marlowe"), creator("Tom", "Quill")]

        self.assertEqual(
            self.name_of_the_copy(), "Marlowe and Quill - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_more_than_two_authors_are_the_first_et_al(self):
        self.book["creators"] = [
            creator("Ada", "Marlowe"),
            creator("Tom", "Quill"),
            creator("Ines", "Okafor"),
        ]

        self.assertEqual(
            self.name_of_the_copy(), "Marlowe et al. - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_a_translator_is_not_counted_among_the_authors(self):
        self.book["creators"] = [creator("Ada", "Marlowe"), creator("Tom", "Quill", "translator")]

        self.assertEqual(
            self.name_of_the_copy(), "Marlowe - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_a_work_with_editors_and_no_author_is_named_for_its_editors(self):
        self.book["creators"] = [
            creator("Ines", "Okafor", "editor"),
            creator("Tove", "Lindqvist", "editor"),
            creator("Tom", "Quill", "seriesEditor"),
        ]

        self.assertEqual(
            self.name_of_the_copy(),
            "Okafor and Lindqvist - 1987 - The Tidewater Almanac [PDF7TDEA].md",
        )

    def test_an_author_with_one_name_such_as_an_institution_is_named_in_full(self):
        # Zotero keeps such a creator under "name", with no first and last name.
        self.book["creators"] = [{"creatorType": "author", "name": "Saltmarsh Harbour Board"}]

        self.assertEqual(
            self.name_of_the_copy(),
            "Saltmarsh Harbour Board - 1987 - The Tidewater Almanac [PDF7TDEA].md",
        )

    def test_a_work_with_no_creators_has_unknown_as_its_author(self):
        self.book["creators"] = []

        self.assertEqual(
            self.name_of_the_copy(), "Unknown - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )

    # -- year --------------------------------------------------------------

    def test_the_year_is_taken_out_of_a_fuller_date(self):
        self.book["date"] = "14 March 1991"

        self.assertEqual(
            self.name_of_the_copy(), "Marlowe - 1991 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_a_work_with_no_date_has_nd_as_its_year(self):
        del self.book["date"]

        self.assertEqual(
            self.name_of_the_copy(), "Marlowe - n.d. - The Tidewater Almanac [PDF7TDEA].md"
        )

    # -- title -------------------------------------------------------------

    def test_zoteros_short_title_is_used_when_there_is_one(self):
        self.book["shortTitle"] = "Tidewater"

        self.assertEqual(self.name_of_the_copy(), "Marlowe - 1987 - Tidewater [PDF7TDEA].md")

    def test_characters_windows_forbids_become_spaces_and_trailing_dots_go(self):
        self.book["title"] = 'Is the Ferry "Late"? Tolls/Fares\\Dues <1850|1900>*...'

        self.assertEqual(
            self.name_of_the_copy(),
            "Marlowe - 1987 - Is the Ferry Late Tolls Fares Dues 1850 1900 [PDF7TDEA].md",
        )

    def test_a_forbidden_character_in_an_authors_name_becomes_a_space_too(self):
        self.book["creators"] = [{"creatorType": "author", "name": "Tide/Toll Office"}]

        self.assertEqual(
            self.name_of_the_copy(), "Tide Toll Office - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_a_long_name_is_held_to_120_characters_by_shortening_the_title_at_a_word(self):
        self.book["title"] = (
            "A Complete and Unabridged Register of Every Sounding Taken Between "
            "the Two Lighthouses during the Years of the Long Tide"
        )

        name = self.name_of_the_copy()

        # 120 characters would end in the middle of "during"; the title stops
        # at the last whole word before it. The key is never shortened.
        self.assertEqual(
            name,
            "Marlowe - 1987 - A Complete and Unabridged Register of Every Sounding Taken "
            "Between the Two Lighthouses [PDF7TDEA].md",
        )
        self.assertLessEqual(len(name), 120)

    def test_a_long_title_with_no_spaces_in_it_is_cut_where_the_room_ends(self):
        # A title in Chinese has no spaces to cut at. It must not be lost whole.
        self.book["title"] = "虚构海岸潮汐年鉴" * 14  # 112 characters

        name = self.name_of_the_copy()

        self.assertEqual(
            name, "Marlowe - 1987 - " + "虚构海岸潮汐年鉴" * 11 + "虚" + " [PDF7TDEA].md"
        )
        self.assertEqual(len(name), 120)

    def test_a_title_is_not_cut_back_to_a_space_near_its_start(self):
        # Going back to the last space would leave only "On".
        self.book["title"] = "On " + "虚构海岸潮汐年鉴" * 14

        self.assertEqual(
            self.name_of_the_copy(),
            "Marlowe - 1987 - On " + "虚构海岸潮汐年鉴" * 10 + "虚构海岸潮汐" + " [PDF7TDEA].md",
        )

    def test_shortening_the_title_leaves_the_year_as_it_was(self):
        del self.book["date"]
        self.book["title"] = (
            "A Complete and Unabridged Register of Every Sounding Taken Between "
            "the Two Lighthouses during the Years of the Long Tide"
        )

        self.assertEqual(
            self.name_of_the_copy(),
            "Marlowe - n.d. - A Complete and Unabridged Register of Every Sounding Taken "
            "Between the Two Lighthouses [PDF7TDEA].md",
        )

    def test_a_very_long_author_is_shortened_too_so_that_year_and_title_keep_their_place(self):
        self.book["creators"] = [
            {
                "creatorType": "author",
                "name": (
                    "The Honourable Board of Commissioners for the Lights, Buoys, "
                    "Beacons and Ferries of the Saltmarsh Estuary"
                ),
            }
        ]

        # The author is held to 50 characters, cut at a whole word.
        self.assertEqual(
            self.name_of_the_copy(),
            "The Honourable Board of Commissioners for the - 1987 - "
            "The Tidewater Almanac [PDF7TDEA].md",
        )

    def test_a_year_before_1000_is_still_four_digits(self):
        self.book["date"] = "0800"

        self.assertEqual(
            self.name_of_the_copy(), "Marlowe - 0800 - The Tidewater Almanac [PDF7TDEA].md"
        )

    def test_a_name_made_only_of_forbidden_characters_counts_as_no_name(self):
        self.book["creators"] = [{"creatorType": "author", "name": "?"}]
        self.book["shortTitle"] = "???"

        self.assertEqual(
            self.name_of_the_copy(), "Unknown - 1987 - The Tidewater Almanac [PDF7TDEA].md"
        )


class TheFileNameIsFixedAtFirstConversion(CommandTest):
    def test_running_convert_again_after_the_work_changed_in_zotero_makes_no_second_copy(self):
        # The copy is known by the key in brackets, not by the rest of its
        # name, so it is found, and reported as up to date, under the name it has.
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        first_name = self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY).name

        book = self.in_zotero(made_up.ALMANAC_ITEM_KEY)
        book["title"] = "The Tidewater Calendar"
        book["creators"] = [creator("Tom", "Quill")]
        book["date"] = "1990"
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual([copy.name for copy in self.copies()], [first_name])
        self.assertIn("1 already converted.\n", report.output)
