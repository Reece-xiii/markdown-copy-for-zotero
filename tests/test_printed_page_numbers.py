"""Printed page numbers: a page is marked with the number printed on it only where that number can be trusted.

A wrong number is worse than a missing one. A number read from a page's
running header or footer is written, as `<!-- Page: 170 -->`, only when it
belongs to a run: pages whose numbers rise by one for each physical page.
A run needs three read numbers.

Each test gives the stand-in engine pages written by hand for the fog bells'
PDF, converts it, and looks at the markers in the copy.
"""

import re

from mdcopy.engine import EdgeLine, PageResult, RunningText
from tests.standins import made_up_library as made_up
from tests.support import CommandTest


def page(
    physical_page: int, header: str = "", footer: str = "", edge_line: str = "", body: str = ""
) -> PageResult:
    """One page as the engine returns it.

    `header` and `footer` are the text of its running header and footer, if
    it has them. `edge_line` is a short line at the very head or foot of the
    page that the engine did not label a running header or footer.
    """
    running_text = []
    if header:
        running_text.append(RunningText("header", header))
    if footer:
        running_text.append(RunningText("footer", footer))
    return PageResult(
        physical_page=physical_page,
        body=body or f"The text of physical page {physical_page}.",
        running_text=tuple(running_text),
        edge_lines=(EdgeLine(edge_line),) if edge_line else (),
    )


def pages_with_headers(*headers: str) -> list[PageResult]:
    """Pages from physical page 1 on, each with this running header. An empty text is a page with none."""
    return [page(number, header=header) for number, header in enumerate(headers, start=1)]


class PrintedPageNumbersTest(CommandTest):
    def convert(self, pages: list[PageResult]) -> None:
        """Convert the fog bells' PDF, of which the engine reads these pages."""
        self.engine.pages_by_pdf[made_up.FOG_PDF] = pages
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(report.exit_code, 0, report.text)
        self.header, self.body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))

    def printed_markers(self) -> dict[int, str | None]:
        """The printed marker of each page of the copy, by physical page. None where a page has none.

        A page is what stands between one physical marker and the next. Its
        printed marker has to be on a line of its own, straight after the
        physical marker and before the page's text.
        """
        markers = {}
        # Splitting at the physical markers gives, in turn, what stands
        # before the first one, then a page's number and that page's lines.
        pieces = re.split(r"^\{(\d+)\}$", self.body, flags=re.MULTILINE)
        for number, lines in zip(pieces[1::2], pieces[2::2]):
            found = [line for line in lines.split("\n") if line.startswith("<!-- Page")]
            self.assertLessEqual(len(found), 1, f"physical page {number} has two printed markers")
            if found:
                self.assertTrue(
                    lines.startswith(f"\n\n{found[0]}\n\n"),
                    f"the printed marker of physical page {number} is not straight after the physical one",
                )
            markers[int(number)] = found[0] if found else None
        return markers

    def printed_numbers(self) -> list[str | None]:
        """What each page's printed marker says, from physical page 1 on: "170", "171 (inferred)" or None."""
        markers = self.printed_markers()
        return [
            marker.removeprefix("<!-- Page: ").removesuffix(" -->") if marker else None
            for _, marker in sorted(markers.items())
        ]


class ANumberThatBelongsToARun(PrintedPageNumbersTest):
    def test_numbers_that_rise_by_one_for_each_physical_page_are_written(self):
        self.convert(pages_with_headers("170", "171", "172"))

        self.assertEqual(
            self.printed_markers(),
            {1: "<!-- Page: 170 -->", 2: "<!-- Page: 171 -->", 3: "<!-- Page: 172 -->"},
        )

    def test_a_page_with_no_trusted_number_carries_its_physical_marker_only(self):
        self.convert(
            [page(1, body="A title page."), page(2, header="170"), page(3, header="171")]
            + [page(4, header="172")]
        )

        self.assertTrue(
            self.body.startswith("\n{1}\n\nA title page.\n\n{2}\n\n<!-- Page: 170 -->\n\n")
        )


class ANumberThatFitsNoRun(PrintedPageNumbersTest):
    def test_a_figure_number_on_a_plate_page_is_not_written(self):
        # Physical page 4 is a plate, with "Figure 7" where the other pages
        # have their number.
        self.convert(pages_with_headers("170", "171", "172", "Figure 7"))

        self.assertEqual(self.printed_numbers(), ["170", "171", "172", None])

    def test_a_single_number_in_a_whole_copy_is_not_written(self):
        self.convert([page(1), page(2, footer="12"), page(3)])

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_numbers_that_do_not_rise_with_the_pages_are_not_written(self):
        # The year of the volume, the same on every page.
        self.convert(pages_with_headers("1987", "1987", "1987"))

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_numbers_are_not_one_run_when_the_count_does_not_fit(self):
        # 12 comes four pages after 10, and 14 two pages after 12: the first
        # does not fit the other two, and two are not a run.
        self.convert(pages_with_headers("10", "", "", "", "12", "", "14"))

        self.assertEqual(self.printed_numbers(), [None] * 7)


class TwoReadNumbersAreNotARun(PrintedPageNumbersTest):
    # A run needs three read numbers (the user, 5 December 2026). Two numbers
    # that happen to rise with the pages are too easily a chance.

    def test_two_numbers_that_fit_each_other_are_not_written(self):
        self.convert([page(1, footer="31"), page(2, footer="32")])

        self.assertEqual(self.printed_numbers(), [None, None])

    def test_two_plates_in_a_row_are_not_numbered_by_their_plate_numbers(self):
        self.convert(
            pages_with_headers("10", "11", "12", "Plate 7", "Plate 8", "13", "14", "15")
        )

        self.assertEqual(
            self.printed_numbers(), ["10", "11", "12", None, None, "13", "14", "15"]
        )

    def test_numbered_headings_do_not_give_a_document_without_page_numbers_any(self):
        # "2 Method" at the top of physical page 3 and "6 Conclusion" at the
        # top of physical page 7: four pages on, and four more.
        self.convert(
            [page(1), page(2), page(3, edge_line="2 Method"), page(4), page(5), page(6)]
            + [page(7, edge_line="6 Conclusion")]
        )

        self.assertEqual(self.printed_numbers(), [None] * 7)

    def test_years_and_letters_on_two_pages_running_are_not_page_numbers(self):
        for headers in (("1914", "1915", ""), ("Smith v Jones", "vi", "")):
            with self.subTest(headers=headers):
                self.convert(pages_with_headers(*headers))

                self.assertEqual(self.printed_numbers(), [None, None, None])


class APageWithNoReadNumberInsideARun(PrintedPageNumbersTest):
    def test_it_gets_an_inferred_number_when_the_count_fits_exactly(self):
        self.convert(pages_with_headers("170", "", "172", "173"))

        self.assertEqual(
            self.printed_markers(),
            {
                1: "<!-- Page: 170 -->",
                2: "<!-- Page: 171 (inferred) -->",
                3: "<!-- Page: 172 -->",
                4: "<!-- Page: 173 -->",
            },
        )

    def test_a_page_whose_own_number_does_not_fit_is_treated_like_one_with_none(self):
        # The engine misread 171 as 111.
        self.convert(pages_with_headers("170", "111", "172", "173"))

        self.assertEqual(self.printed_numbers(), ["170", "171 (inferred)", "172", "173"])


class TheRunTestIsReadLoosely(PrintedPageNumbersTest):
    def test_an_article_whose_numbers_are_read_on_every_second_page_only_is_one_run(self):
        # The engine lost the running header of every left-hand page. The
        # last page is a left-hand page: it lies after the last read number.
        self.convert(
            [
                page(1, footer="211"),
                page(2),
                page(3, header="213"),
                page(4),
                page(5, header="215"),
                page(6),
            ]
        )

        self.assertEqual(
            self.printed_numbers(),
            ["211", "212 (inferred)", "213", "214 (inferred)", "215", None],
        )

    def test_read_numbers_far_apart_are_one_run_when_the_count_fits_exactly(self):
        self.convert(pages_with_headers("10", "", "", "", "14", "", "", "", "18"))

        self.assertEqual(
            self.printed_numbers(),
            ["10"] + [f"{n} (inferred)" for n in (11, 12, 13)] + ["14"]
            + [f"{n} (inferred)" for n in (15, 16, 17)] + ["18"],
        )


class ARunIsNeverContinued(PrintedPageNumbersTest):
    def test_not_before_its_first_read_number_and_not_after_its_last(self):
        self.convert(pages_with_headers("", "", "50", "51", "52", "", ""))

        self.assertEqual(self.printed_numbers(), [None, None, "50", "51", "52", None, None])

    def test_the_bodys_numbering_is_not_carried_back_into_the_front_matter(self):
        # Four pages of front matter with no number, then the body from page 1.
        # Counting back would number the title page -3.
        self.convert(
            [page(n) for n in range(1, 5)]
            + [page(5, footer="1"), page(6, header="2"), page(7, header="3")]
        )

        self.assertEqual(self.printed_numbers(), [None, None, None, None, "1", "2", "3"])


class TheMetadataHeaderCountsThePages(PrintedPageNumbersTest):
    def test_it_says_how_many_pages_have_a_read_number_an_inferred_one_or_none(self):
        self.convert(pages_with_headers("", "170", "", "172", "173"))

        self.assertEqual(self.header["page_count"], 5)
        self.assertEqual(self.header["printed_pages_read"], 3)
        self.assertEqual(self.header["printed_pages_inferred"], 1)
        self.assertEqual(self.header["printed_pages_none"], 1)

    def test_the_index_says_the_same(self):
        self.convert(pages_with_headers("170", "", "172", "173"))

        line = self.index()[0]
        self.assertEqual(
            (line["printed_pages_read"], line["printed_pages_inferred"], line["printed_pages_none"]),
            (3, 1, 0),
        )


class SeveralNumbersOnOnePage(PrintedPageNumbersTest):
    def test_the_one_that_belongs_to_the_run_is_the_page_number_wherever_it_stands(self):
        # A journal's running header: on left-hand pages the number of its
        # issue stands before the page number, and on right-hand pages a year
        # stands after it.
        self.convert(
            pages_with_headers(
                "Coasts, issue 31, page 212",
                "213 Okafor: Harbour Lights, 2014",
                "Coasts, issue 32, page 214",
            )
        )

        self.assertEqual(self.printed_numbers(), ["212", "213", "214"])

    def test_a_number_in_the_header_and_one_in_the_footer_are_both_looked_at(self):
        # A number of the section is in the header and the page's in the footer.
        self.convert(
            [
                page(1, header="Section 8", footer="170"),
                page(2, header="Section 12", footer="171"),
                page(3, header="Section 40", footer="172"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["170", "171", "172"])


class ANumberThatIsPartOfSomethingElse(PrintedPageNumbersTest):
    def test_the_parts_of_a_section_number_are_not_numbers_standing_by_themselves(self):
        # Numbered headings at the top of three pages, which the engine gives
        # as edge lines. Taken apart, "4.1", "4.2" and "6.3" would give 1, 2
        # and 3 on three pages running.
        self.convert(
            [
                page(1, edge_line="4.1 Method"),
                page(2, edge_line="4.2 Sample"),
                page(3, edge_line="6.3 Analysis"),
            ]
        )

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_nor_are_the_parts_of_a_time_a_date_or_a_number_with_a_comma(self):
        # Each of these rises by one from page to page in its last part.
        for headers in (
            ("Received at 9:11", "Received at 8:12", "Received at 7:13"),
            ("Entry of 21/3", "Entry of 22/4", "Entry of 23/5"),
            ("Item 4,101", "Item 5,102", "Item 6,103"),
        ):
            with self.subTest(headers=headers):
                self.convert(pages_with_headers(*headers))

                self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_a_page_number_with_a_full_stop_or_brackets_round_it_is_still_read(self):
        self.convert([page(1, footer="[170]"), page(2, footer="p. 171."), page(3, footer="— 172 —")])

        self.assertEqual(self.printed_numbers(), ["170", "171", "172"])


class ANumberThatDoesNotMoveOnWithThePages(PrintedPageNumbersTest):
    # A page number moves on with every page. A number that is read again a
    # page or two later is something else: a chapter's number, a volume's.

    def test_chapter_numbers_do_not_make_a_run_where_chapters_begin_and_end(self):
        # Chapter 3 ends on physical page 3, chapter 4 is the one page after
        # it, and chapter 5 begins on physical page 5. On those three pages
        # the chapters' numbers rise with the pages, as page numbers would.
        self.convert(
            pages_with_headers(
                "Chapter 3", "Chapter 3", "Chapter 3", "Chapter 4", "Chapter 5", "Chapter 5"
            )
        )

        self.assertEqual(self.printed_numbers(), [None] * 6)

    def test_it_does_not_stop_the_edge_lines_being_searched(self):
        # The running header holds the chapter's number and nothing else. The
        # page's own number is in an edge line.
        self.convert(
            [
                page(1, header="Chapter 3", edge_line="170"),
                page(2, header="Chapter 3", edge_line="171"),
                page(3, header="Chapter 4", edge_line="172"),
                page(4, header="Chapter 4", edge_line="173"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["170", "171", "172", "173"])

    def test_nor_does_one_that_comes_back_on_every_second_page(self):
        # Left-hand pages carry the chapter's number in their running header,
        # right-hand pages carry no running header at all.
        self.convert(
            [
                page(1, header="Chapter 3", edge_line="170"),
                page(2, edge_line="171"),
                page(3, header="Chapter 3", edge_line="172"),
                page(4, edge_line="173"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["170", "171", "172", "173"])

    def test_two_numberings_whose_numbers_cross_are_not_cut_into_two_runs(self):
        # The headers number the pages 5 to 12; the footers count the pages
        # of the file, 1 to 8. The numbers 5 to 8 stand in both, on different
        # pages. As many read numbers each: neither is written. Above all,
        # the first four pages are not numbered 1 to 4.
        self.convert([page(n, header=str(n + 4), footer=str(n)) for n in range(1, 9)])

        self.assertEqual(self.printed_numbers(), [None] * 8)


class TwoRunsThatClaimTheSamePages(PrintedPageNumbersTest):
    def test_the_run_with_more_read_numbers_is_the_one_that_is_written(self):
        # Five numbers in the headers, and three in the footers of the pages
        # in the middle, which rise with the pages too.
        self.convert(
            [
                page(1, header="170"),
                page(2, header="171", footer="50"),
                page(3, header="172", footer="51"),
                page(4, header="173", footer="52"),
                page(5, header="174"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["170", "171", "172", "173", "174"])

    def test_with_as_many_read_numbers_each_neither_is_written(self):
        # Two numberings on the same pages, and nothing to say which is the
        # book's own. A wrong number is worse than a missing one.
        self.convert(
            [
                page(1, header="10", footer="50"),
                page(2, header="11", footer="51"),
                page(3, header="12", footer="52"),
            ]
        )

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_two_runs_that_are_equals_are_still_in_the_way_of_a_weaker_one(self):
        # Four numbers in the headers and four in the footers of physical
        # pages 1 to 4, and neither is written. A third run, of three, shares
        # physical pages 3 and 4 with them: it is not written either.
        self.convert(
            [
                page(1, header="10", footer="50"),
                page(2, header="11", footer="51"),
                page(3, header="12", footer="52 and 90"),
                page(4, header="13", footer="53 and 91"),
                page(5, footer="92"),
            ]
        )

        self.assertEqual(self.printed_numbers(), [None] * 5)

    def test_a_run_that_lost_to_a_stronger_one_does_not_stand_in_the_way_of_a_third(self):
        # Three runs. The first, of five numbers, beats the second, of three,
        # on physical pages 4 and 5. The third, of three, shares physical
        # page 6 with the second and nothing with the first: once the second
        # is out, nothing speaks against it.
        self.convert(
            [
                page(1, header="10"),
                page(2, header="11"),
                page(3, header="12"),
                page(4, header="13", footer="50"),
                page(5, header="14", footer="51"),
                page(6, header="90", footer="52"),
                page(7, header="91"),
                page(8, header="92"),
            ]
        )

        self.assertEqual(
            self.printed_numbers(), ["10", "11", "12", "13", "14", "90", "91", "92"]
        )

    def test_runs_that_follow_one_another_are_both_written(self):
        # Two plates that the book does not count stand between page 12 and page 13.
        self.convert(pages_with_headers("10", "11", "12", "", "", "13", "14", "15"))

        self.assertEqual(
            self.printed_numbers(), ["10", "11", "12", None, None, "13", "14", "15"]
        )


class ARunReachesAcrossPagesWhereItsNumbersWereLost(PrintedPageNumbersTest):
    def test_numbered_poems_do_not_take_the_place_of_page_numbers_that_were_lost(self):
        # Each page holds one numbered poem, whose heading the engine gives
        # as an edge line. The footers number the pages 11 to 23, and the
        # engine lost them on physical pages 6 to 8: there the edge lines are
        # searched, and the poems' numbers rise with the pages.
        self.convert(
            [page(n, footer=str(10 + n), edge_line=f"Poem {40 + n}") for n in range(1, 6)]
            + [page(n, edge_line=f"Poem {40 + n}") for n in range(6, 9)]
            + [page(n, footer=str(10 + n), edge_line=f"Poem {40 + n}") for n in range(9, 14)]
        )

        self.assertEqual(
            self.printed_numbers()[4:9],
            ["15", "16 (inferred)", "17 (inferred)", "18 (inferred)", "19"],
        )


class ASingleNumberAtTheEndOfARun(PrintedPageNumbersTest):
    # One read number does not carry a run across pages that were numbered
    # otherwise.

    def test_it_does_not_carry_the_run_over_pages_that_were_read_otherwise(self):
        # Pages 101 to 106, two plates the book does not count, then pages
        # 107 to 110. The last page also carries a stray "112", which is what
        # the first six pages would make of it if the plates were counted.
        self.convert(
            [page(n, header=str(100 + n)) for n in range(1, 7)]
            + [page(7), page(8)]
            + [page(9, header="107"), page(10, header="108"), page(11, header="109")]
            + [page(12, header="110", footer="112")]
        )

        self.assertEqual(
            self.printed_numbers(),
            ["101", "102", "103", "104", "105", "106", None, None, "107", "108", "109", "110"],
        )

    def test_nor_when_only_one_number_of_the_other_run_stands_in_between(self):
        # Pages 101 to 106, two plates the book does not count, then pages
        # 107 to 113. The engine read 107, misread 108 as 110, lost the next
        # two and read the last three. The 110 is just what the first six
        # pages would make of that page if the plates were counted.
        self.convert(
            pages_with_headers(
                "101", "102", "103", "104", "105", "106", "", "", "107", "110", "", "",
                "111", "112", "113",
            )
        )

        self.assertEqual(
            self.printed_numbers(),
            ["101", "102", "103", "104", "105", "106"] + [None] * 6 + ["111", "112", "113"],
        )

    def test_as_a_letter_far_into_the_body_it_does_not_cost_the_front_matter_its_numerals(self):
        # The front matter is numbered i to iv and the body from 1. On the
        # tenth physical page the running header ends in an X, which read as
        # a numeral is ten.
        self.convert(
            [page(1, footer="i"), page(2, footer="ii"), page(3, footer="iii"), page(4, footer="iv")]
            + [page(4 + n, footer=str(n)) for n in range(1, 6)]
            + [page(10, header="MALCOLM X", footer="6")]
        )

        self.assertEqual(
            self.printed_numbers(), ["i", "ii", "iii", "iv", "1", "2", "3", "4", "5", "6"]
        )


class ANumberInAnEdgeLine(PrintedPageNumbersTest):
    # An edge line is a short line at the very head or foot of a page that
    # the engine labelled as text or a heading, not as a running header or
    # footer (spec SQ-29).

    def test_it_is_read_when_the_running_header_and_footer_hold_no_number(self):
        # The article again. On its left-hand pages the engine took the
        # running header for ordinary text, so it comes as an edge line.
        self.convert(
            [
                page(1, footer="211"),
                page(2, edge_line="212 Okafor and Lindqvist"),
                page(3, header="213"),
                page(4, edge_line="214 Okafor and Lindqvist"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["211", "212", "213", "214"])
        self.assertEqual(self.header["printed_pages_read"], 4)

    def test_it_must_fit_a_run_like_any_other(self):
        # A numbered heading at the top of one page.
        self.convert([page(1), page(2, edge_line="2 The Keepers"), page(3)])

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_the_edge_lines_are_not_searched_when_the_running_text_holds_a_number(self):
        # Physical page 2 has a running header with a number in it, the
        # volume's. Its edge line is then not looked at, so its page number
        # is not a read one; it is worked out from the pages around it.
        self.convert(
            [
                page(1, header="212"),
                page(2, header="Volume 9", edge_line="213"),
                page(3, header="214"),
                page(4, header="215"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["212", "213 (inferred)", "214", "215"])

    def test_the_line_itself_is_left_where_it_is(self):
        self.convert(
            [
                page(1, edge_line="14 The Keepers", body="## 14 The Keepers\n\nThey kept ledgers."),
                page(2, edge_line="15 The Keepers", body="## 15 The Keepers\n\nAnd lamps."),
                page(3, edge_line="16 The Keepers", body="## 16 The Keepers\n\nAnd bells."),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["14", "15", "16"])
        self.assertIn("\n## 14 The Keepers\n\nThey kept ledgers.\n", self.body)


class AFootnotesNumber(PrintedPageNumbersTest):
    def test_at_the_foot_of_a_page_it_is_never_taken_for_the_pages_number(self):
        # Three pages, each ending in a note, and the notes' numbers rise by
        # one from page to page as page numbers would. A note is part of the
        # body: it is no running footer and no edge line.
        self.convert(
            [
                page(1, body="The lamp was lit at dusk.\n\n<sup>7</sup> The keeper's ledger."),
                page(2, body="The oil ran short in March.\n\n<sup>8</sup> The same ledger."),
                page(3, body="A new keeper came in May.\n\n9 The harbour board's minutes."),
            ]
        )

        self.assertEqual(self.printed_numbers(), [None, None, None])


class RomanNumerals(PrintedPageNumbersTest):
    # A roman numeral follows the same rules as an arabic number (spec SQ-30).

    def test_numerals_that_rise_by_one_for_each_physical_page_are_written(self):
        self.convert([page(1, footer="ix"), page(2, footer="x"), page(3, footer="xi")])

        self.assertEqual(
            self.printed_markers(),
            {1: "<!-- Page: ix -->", 2: "<!-- Page: x -->", 3: "<!-- Page: xi -->"},
        )

    def test_a_gap_inside_a_run_of_numerals_gets_an_inferred_numeral(self):
        self.convert([page(1, footer="x"), page(2), page(3, footer="xii"), page(4, footer="xiii")])

        self.assertEqual(self.printed_markers()[2], "<!-- Page: xi (inferred) -->")

    def test_a_roman_run_and_an_arabic_run_are_never_joined(self):
        # The front matter is numbered i to iii, the body 6 to 8. Counted as
        # plain numbers they would be one run, with the two pages between
        # them as 4 and 5.
        self.convert(
            [page(1, footer="i"), page(2, footer="ii"), page(3, footer="iii"), page(4), page(5)]
            + [page(6, footer="6"), page(7, footer="7"), page(8, footer="8")]
        )

        self.assertEqual(self.printed_numbers(), ["i", "ii", "iii", None, None, "6", "7", "8"])

    def test_numerals_in_capitals_are_written_and_inferred_in_capitals(self):
        self.convert([page(1, footer="IX"), page(2), page(3, footer="XI"), page(4, footer="XII")])

        self.assertEqual(self.printed_numbers(), ["IX", "X (inferred)", "XI", "XII"])

    def test_letters_that_are_no_numeral_written_the_usual_way_are_not_read(self):
        # "iiii" adds up to four, but a page is not numbered so; were it
        # read, it would make a run with the "v" and the "vi" after it.
        self.convert([page(1, footer="iiii"), page(2, footer="v"), page(3, footer="vi")])

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_letters_that_add_up_to_more_than_these_letters_reach_are_not_read(self):
        # Without the letters d and m a numeral reaches 399. "cccc" is not
        # how anyone writes 400.
        self.convert([page(1, footer="cccc"), page(2, footer="cccci"), page(3, footer="ccccii")])

        self.assertEqual(self.printed_numbers(), [None, None, None])

    def test_letters_such_as_md_in_a_header_are_not_taken_for_a_number(self):
        # Read as a roman numeral, "MD" would be 1500. The header would then
        # hold a number, and the page's edge line would not be searched.
        self.convert(
            [
                page(1, header="170"),
                page(2, header="Ada Brine MD", edge_line="171"),
                page(3, header="172"),
                page(4, header="173"),
            ]
        )

        self.assertEqual(self.printed_numbers(), ["170", "171", "172", "173"])
