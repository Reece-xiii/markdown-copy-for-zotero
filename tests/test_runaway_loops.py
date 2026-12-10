"""Runaway loops: when the engine repeats a phrase that is not on the page, the copy cuts it and says so.

Within one line, a cycle of one to five words that comes ten times or more
back to back is a loop (spec section C). The first cycle is kept, the rest
is cut, and a comment stands at the place. The copy's warnings name the
physical page, the phrase and the count, and `mdcopy status` lists the copy.

The made-up lines below are in the shapes of the four known cases (the
local test material is not in the repository): a phrase of three words about
sixty times; one word about 250 times; a loop inside a table row; and a loop
of a command and a number.
"""

from mdcopy.engine import PageResult
from tests.standins import made_up_library as made_up
from tests.support import CommandTest


def repeated(phrase: str, times: int) -> str:
    """The phrase that many times, back to back, with a space between."""
    return " ".join([phrase] * times)


class RunawayLoopTest(CommandTest):
    def convert(self, *bodies: str) -> None:
        """Convert the fog bells' PDF, whose pages the engine reads as these bodies."""
        self.engine.pages_by_pdf[made_up.FOG_PDF] = [
            PageResult(physical_page=number, body=body)
            for number, body in enumerate(bodies, start=1)
        ]
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--redo")
        self.assertEqual(report.exit_code, 0, report.text)
        self.header, self.body = self.header_and_body(self.copy_of(made_up.FOG_ATTACHMENT_KEY))


class ALoopIsReported(RunawayLoopTest):
    def test_a_phrase_of_three_words_sixty_times_names_the_page_the_phrase_and_the_count(self):
        # The shape of the two-column article's runaway: garbled words, then
        # the loop, then a cut-off end.
        line = "Stamped and so forth " + repeated("the bell rang", 61) + " the be"
        self.convert("The fog lifted.", "A heading\n\n" + line)

        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 2: "the bell rang", 61 times running. '
                "All but the first were cut."
            ],
        )

    def test_one_word_about_250_times_is_reported_as_that_word(self):
        # The shape of the second scanned book's runaway. The shortest cycle
        # is the one named: not "Notes notes", 128 times.
        self.convert("Notes " + repeated("notes", 255) + " and then more words")

        self.assertEqual(
            self.header["warnings"],
            ['Runaway repetition on physical page 1: "Notes", 256 times running. All but the first were cut.'],
        )

    def test_a_loop_of_a_command_and_a_number_is_found(self):
        # The shape of a runaway with mathematics reading off: a command left
        # in the text, with a number after it. The phrase is named from its
        # first letter, so that it can be searched for in the body as it is.
        self.convert("The sequence runs " + repeated(r"\nightharpoonup 6", 103) + " 7 8")

        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 1: "nightharpoonup 6", 103 times running. '
                "All but the first were cut."
            ],
        )

    def test_a_loop_inside_a_table_row_is_found(self):
        # The shape of the born-digital book's index page, written as a table:
        # the loop runs inside one cell.
        row = "| Signals, " + repeated("the state of", 157) + " | 12, 31 |"
        self.convert("| Entry | Pages |\n|---|---|\n" + row)

        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 1: "the state of", 157 times running. '
                "All but the first were cut."
            ],
        )

    def test_each_loop_is_named_in_the_order_of_the_pages(self):
        self.convert(
            "First " + repeated("the bell rang", 12),
            "The fog lifted.",
            repeated("bell", 30) + " and " + repeated("the horn", 11),
        )

        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 1: "the bell rang", 12 times running. '
                "All but the first were cut.",
                'Runaway repetition on physical page 3: "bell", 30 times running. '
                "All but the first were cut.",
                'Runaway repetition on physical page 3: "the horn", 11 times running. '
                "All but the first were cut.",
            ],
        )


class ALoopIsCutWhereItStands(RunawayLoopTest):
    def test_the_first_cycle_is_kept_and_the_rest_is_cut_with_a_comment_at_the_place(self):
        # The stray words before and after the loop stay, and so does the
        # rest of the page.
        line = "Stamped and so forth " + repeated("the bell rang", 61) + " the be"
        self.convert("A heading\n\n" + line + "\nThe fog lifted.")

        self.assertEqual(
            self.body,
            "\n{1}\n\nA heading\n\n"
            "Stamped and so forth the bell rang <!-- Runaway repetition cut: 60 more times --> the be\n"
            "The fog lifted.\n",
        )

    def test_inside_a_table_row_only_its_cell_changes(self):
        row = "| Signals, " + repeated("the state of", 157) + " | 12, 31 |"
        self.convert("| Entry | Pages |\n|---|---|\n" + row)

        self.assertEqual(
            self.body,
            "\n{1}\n\n| Entry | Pages |\n|---|---|\n"
            "| Signals, the state of <!-- Runaway repetition cut: 156 more times --> | 12, 31 |\n",
        )

    def test_a_command_keeps_its_backslash_and_the_numbers_after_the_loop_stay(self):
        self.convert("The sequence runs " + repeated(r"\nightharpoonup 6", 103) + " 7 8")

        self.assertEqual(
            self.body,
            "\n{1}\n\nThe sequence runs \\nightharpoonup 6 "
            "<!-- Runaway repetition cut: 102 more times --> 7 8\n",
        )

    def test_two_loops_on_one_line_are_each_cut(self):
        self.convert(repeated("bell", 30) + " and " + repeated("the horn", 11) + ".")

        self.assertEqual(
            self.body,
            "\n{1}\n\nbell <!-- Runaway repetition cut: 29 more times --> and "
            "the horn <!-- Runaway repetition cut: 10 more times -->.\n",
        )

    def test_a_short_stray_line_beside_a_loop_stays(self):
        # Short lines the engine invented next to a loop are not loops, and
        # the folder README says they stay.
        self.convert("the be\n" + repeated("the bell rang", 20) + "\nng the bell")

        self.assertEqual(
            self.body,
            "\n{1}\n\nthe be\nthe bell rang <!-- Runaway repetition cut: 19 more times -->\nng the bell\n",
        )


class InsideAFormulaALoopIsReportedAndNotCut(RunawayLoopTest):
    # Real mathematics can hold the same entry ten times running. Cut, it
    # would be a broken or wrong formula, and the count would not restore it.

    def test_a_matrix_with_ten_equal_entries_in_a_row_stays_whole(self):
        matrix = r"$$\begin{pmatrix} " + " & ".join(["0"] * 10) + r" \\ 1 & 2 \end{pmatrix}$$"
        self.convert("The zero row:\n\n" + matrix + "\n\nThe fog lifted.")

        self.assertEqual(self.body, "\n{1}\n\nThe zero row:\n\n" + matrix + "\n\nThe fog lifted.\n")
        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 1: "0", 10 times running. '
                "It stands in a formula and was not cut."
            ],
        )

    def test_a_loop_in_the_prose_beside_a_formula_is_still_cut(self):
        # A sum of equal terms inside the line, then a runaway in the prose.
        line = "So $" + " + ".join(["1"] * 10) + "$ and " + repeated("the bell rang", 12) + "."
        self.convert(line)

        self.assertEqual(
            self.body,
            "\n{1}\n\nSo $" + " + ".join(["1"] * 10) + "$ and the bell rang "
            "<!-- Runaway repetition cut: 11 more times -->.\n",
        )
        self.assertEqual(
            self.header["warnings"],
            [
                'Runaway repetition on physical page 1: "1", 10 times running. '
                "It stands in a formula and was not cut.",
                'Runaway repetition on physical page 1: "the bell rang", 12 times running. '
                "All but the first were cut.",
            ],
        )

    def test_an_escaped_dollar_sign_does_not_open_a_formula(self):
        self.convert(r"It cost \$5 and " + repeated("the bell rang", 12) + r" \$6.")

        self.assertEqual(
            self.body,
            "\n{1}\n\nIt cost \\$5 and the bell rang "
            "<!-- Runaway repetition cut: 11 more times --> \\$6.\n",
        )

    def test_a_display_formula_set_over_several_lines_stays_whole(self):
        matrix = "$$\\begin{pmatrix}\n" + " & ".join(["0"] * 10) + " \\\\\n1 & 2\n\\end{pmatrix}$$"
        self.convert(matrix + "\n\n" + repeated("the bell rang", 12))

        self.assertEqual(
            self.body,
            "\n{1}\n\n" + matrix + "\n\nthe bell rang <!-- Runaway repetition cut: 11 more times -->\n",
        )


class WhatIsNotALoop(RunawayLoopTest):
    def test_a_table_row_with_the_same_mark_in_twelve_cells_raises_nothing(self):
        # Each cell of a table row is looked at on its own. A row of marks is
        # a loop if read as one line, and it is on the page.
        self.convert("| Bell | " + " | ".join(["x"] * 12) + " |")

        self.assertEqual(self.header["warnings"], [])

    def test_markup_tags_are_not_words(self):
        # The engine writes a break inside a table cell as <br>, and a run of
        # them is no loop.
        self.convert("| Bell | " + "<br>" * 12 + " |\n" + "<sup>1</sup> " * 4 + "The fog lifted.")

        self.assertEqual(self.header["warnings"], [])

    def test_a_phrase_that_comes_nine_times_running_raises_nothing(self):
        self.convert("Then " + repeated("the bell rang", 9) + " and stopped.")

        self.assertEqual(self.header["warnings"], [])

    def test_a_phrase_that_comes_twenty_times_on_a_page_but_never_back_to_back_raises_nothing(self):
        self.convert(
            "\n".join(f"At {hour} o'clock the bell rang twice." for hour in range(20))
            + "\n"
            + " ".join(f"the bell rang {hour}" for hour in range(20))
        )

        self.assertEqual(self.header["warnings"], [])

    def test_ten_times_running_on_two_lines_is_not_a_loop(self):
        # A loop is within one line.
        self.convert(repeated("the bell rang", 5) + "\n" + repeated("the bell rang", 5))

        self.assertEqual(self.header["warnings"], [])


class StatusListsTheCopies(RunawayLoopTest):
    def setUp(self):
        super().setUp()
        # The fog bells' copy carries a loop and a warning of noise cleaning;
        # the almanac's carries the warning of noise cleaning only.
        self.engine.pages_by_pdf[made_up.ALMANAC_PDF] = [
            PageResult(physical_page=1, body="#\n\nThe tide came in.")
        ]
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.convert("#\n\nThe fog lifted.", "Then " + repeated("the bell rang", 40))
        self.fog_label = self.copy_of(made_up.FOG_ATTACHMENT_KEY).stem

    def test_status_lists_the_copies_that_carry_a_warning_of_runaway_repetition(self):
        report = self.mdcopy("status")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn(f"Runaway repetition (the engine repeated a phrase): 1 Markdown copy\n  {self.fog_label}\n", report.output)

    def test_a_copy_taken_in_on_a_new_computer_is_listed_too(self):
        (self.data_folder / "catalogue.sqlite").unlink()

        report = self.mdcopy("status")

        self.assertIn(f"Runaway repetition (the engine repeated a phrase): 1 Markdown copy\n  {self.fog_label}\n", report.output)
