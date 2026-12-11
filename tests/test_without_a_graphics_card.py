"""Without a graphics card, `convert` warns how slow the engine will be and asks before it starts.

The engine says, when asked to describe itself, whether it sees a graphics
card. The stand-in sees one unless a test takes it away.

The real engine takes some seconds to say so, which is too long a silence
before the question every run asks (spec SQ-47). So this is a second
question, after that one, worded apart from it, and Enter alone means no.
"""

from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class AComputerWithoutAGraphicsCard(CommandTest):
    def setUp(self):
        super().setUp()
        self.engine.graphics_card = None

    def test_convert_warns_and_converts_nothing_unless_the_user_says_yes(self):
        # Enter at the question every run asks, and Enter again at this one.
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="\n\n")

        self.assertTrue(
            report.output.endswith(
                "Go on? [Y/n] \n"
                "\n"
                "The engine is not using a graphics card.\n"
                "Without one a page takes about 4 minutes, not 5 to 10 seconds.\n"
                "Go on without a graphics card? [y/N] \n"
                "Nothing was converted.\n"
            ),
            report.output,
        )
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.attachments_copied(), set())

    def test_any_answer_but_yes_converts_nothing(self):
        for answer in ("n\n", "no\n", "maybe\n", ""):
            with self.subTest(typed=answer):
                report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="\n" + answer)

                self.assertIn("Nothing was converted.", report.output)
                self.assertEqual(report.exit_code, 0)
                self.assertEqual(self.attachments_copied(), set())

    def test_an_answer_that_is_neither_yes_nor_no_is_asked_again(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="\nmaybe\nn\n")

        # And after its n the settings are not shown: that is for "Go on?"
        # alone (the user, 11 December 2026).
        self.assertTrue(
            report.output.endswith(
                "Go on without a graphics card? [y/N] maybe\n"
                "Answer y or n.\n"
                "Go on without a graphics card? [y/N] n\n"
                "Nothing was converted.\n"
            ),
            report.output,
        )

    def test_the_user_says_yes_and_the_run_goes_on(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="\nyes\n")

        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.FOG_ATTACHMENT_KEY)

    def test_it_is_not_reached_when_the_first_question_is_answered_no(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="n\n")

        self.assertNotIn("not using a graphics card", report.output)
        self.assertNotIn("Go on without a graphics card?", report.output)

    def test_yes_given_beforehand_answers_it_too_and_the_warning_is_still_shown(self):
        # A run that nobody watches can go on without a graphics card; its
        # log then says why it was slow.
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, "--yes")

        self.assertNotIn("Go on?", report.output)
        before_the_run, _, _ = report.output.partition("File 1 of 1")
        self.assertTrue(
            before_the_run.endswith(
                "\n"
                "The engine is not using a graphics card.\n"
                "Without one a page takes about 4 minutes, not 5 to 10 seconds.\n"
                "\n"
            ),
            before_the_run,
        )
        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.FOG_ATTACHMENT_KEY)

    def test_nothing_is_asked_when_there_is_nothing_to_convert(self):
        self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="")

        self.assertNotIn("not using a graphics card", report.output)
        self.assertNotIn("Go on?", report.output)
        self.assertEqual(report.exit_code, 0, report.text)

    def test_a_run_of_e_books_only_is_not_warned(self):
        # An e-book is read without the engine, so the card does not matter.
        self.mdcopy("convert", made_up.PILOT_CITATION_KEY)

        report = self.mdcopy("convert", made_up.PILOT_CITATION_KEY, "--retry-failures")

        self.assertNotIn("not using a graphics card", report.output)


class AComputerWithAGraphicsCard(CommandTest):
    def test_convert_does_not_speak_of_it(self):
        report = self.mdcopy("convert", made_up.FOG_CITATION_KEY, typed="\n")

        self.assertNotIn("graphics card", report.output)
        self.assertEqual(report.output.count("Go on?"), 1)
        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.FOG_ATTACHMENT_KEY)
