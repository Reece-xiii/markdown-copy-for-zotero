"""The install script's own decisions: which PyTorch build suits the card, and
the launcher's folder on the user's path.

The rest of the install script talks to Windows, the internet and pip, and is
checked by hand on the reference machine (the user's choice of 8 December
2026, ticket 19). These tests call the two decisions directly.
"""

import unittest

from mdcopy import install

# What the NVIDIA driver's own tool says, asked as the install script asks it,
# for the card of the reference machine.
REFERENCE_CARD = "NVIDIA GeForce RTX 5060 Ti, 16311, 12.0, 621.47\n"


class WhichPyTorchBuildSuitsTheCard(unittest.TestCase):
    def build_for(self, driver_tool_says: str) -> install.CardVerdict:
        cards = install.cards_in(driver_tool_says)
        self.assertEqual(len(cards), 1)
        return install.build_for(cards[0])

    def test_a_recent_card_with_a_recent_driver_gets_the_cuda_13_build(self):
        verdict = self.build_for(REFERENCE_CARD)
        self.assertEqual(verdict.build, install.CUDA_13_0)

    def test_a_card_too_old_for_cuda_13_gets_the_cuda_12_6_build(self):
        # A card of 2016: compute capability 6.1, which CUDA 13.0 builds leave out.
        verdict = self.build_for("NVIDIA GeForce GTX 1080, 8192, 6.1, 566.36\n")
        self.assertEqual(verdict.build, install.CUDA_12_6)

    def test_a_card_that_both_builds_read_on_gets_cuda_12_6_when_the_driver_is_too_old_for_13(self):
        # Driver 566.36 is older than the 580 that CUDA 13.0 needs, and new
        # enough for CUDA 12.6 (560.76 on Windows); the card is in both builds.
        verdict = self.build_for("NVIDIA GeForce RTX 3060, 12288, 8.6, 566.36\n")
        self.assertEqual(verdict.build, install.CUDA_12_6)

    def test_a_card_only_cuda_13_reads_on_with_an_older_driver_gets_no_build_and_the_driver_to_update(self):
        verdict = self.build_for("NVIDIA GeForce RTX 5060 Ti, 16311, 12.0, 566.36\n")
        self.assertIsNone(verdict.build)
        self.assertIn("driver 566.36", verdict.why_not)
        self.assertIn("580 or later", verdict.why_not)

    def test_an_older_card_with_a_driver_too_old_for_cuda_12_6_gets_no_build(self):
        verdict = self.build_for("NVIDIA GeForce GTX 1080, 8192, 6.1, 531.14\n")
        self.assertIsNone(verdict.build)
        self.assertIn("driver 531.14", verdict.why_not)
        self.assertIn("560.76 or later", verdict.why_not)

    def test_a_card_older_than_any_build_gets_no_build_and_no_advice_to_update_the_driver(self):
        verdict = self.build_for("NVIDIA GeForce GTX 780, 3072, 3.5, 474.44\n")
        self.assertIsNone(verdict.build)
        self.assertIn("too old for PyTorch", verdict.why_not)
        self.assertNotIn("driver", verdict.why_not)


class ReadingTheDriversTool(unittest.TestCase):
    def test_a_failure_of_the_tool_is_no_card(self):
        said = "NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver.\n"
        self.assertEqual(install.cards_in(said), [])

    def test_a_card_whose_values_cannot_be_read_is_left_out(self):
        # An old driver answers "[N/A]" for a field it does not know.
        said = "NVIDIA GeForce GTX 780, 3072, [N/A], 391.35\n" + REFERENCE_CARD
        self.assertEqual([card.name for card in install.cards_in(said)], ["NVIDIA GeForce RTX 5060 Ti"])

    def test_two_cards_are_read_in_the_order_the_tool_gives_them(self):
        said = REFERENCE_CARD + "NVIDIA RTX A4000, 16376, 8.6, 581.15\n"
        self.assertEqual(
            [card.name for card in install.cards_in(said)],
            ["NVIDIA GeForce RTX 5060 Ti", "NVIDIA RTX A4000"],
        )


class TheLaunchersFolderOnTheUsersPath(unittest.TestCase):
    FOLDER = r"C:\Users\someone\mdcopy\command"

    def test_it_is_added_at_the_end_and_the_rest_is_kept(self):
        before = r"C:\Users\someone\AppData\Local\Microsoft\WindowsApps;%USERPROFILE%\bin"
        self.assertEqual(install.path_with(before, self.FOLDER), before + ";" + self.FOLDER)

    def test_it_is_not_added_twice(self):
        # Windows reads a path's folders without regard to capitals, and with
        # or without a closing backslash.
        before = r"C:\Tools;c:\users\someone\MDCOPY\command\;D:\bin"
        self.assertEqual(install.path_with(before, self.FOLDER), before)

    def test_on_an_empty_path_it_stands_alone(self):
        self.assertEqual(install.path_with("", self.FOLDER), self.FOLDER)

    def test_after_a_path_ending_in_a_separator_no_empty_entry_is_made(self):
        self.assertEqual(install.path_with(r"C:\Tools;", self.FOLDER), r"C:\Tools;" + self.FOLDER)

    def test_taking_it_off_leaves_every_other_folder_as_it_was(self):
        before = r"C:\Tools;C:\Users\someone\mdcopy\command;%USERPROFILE%\bin"
        self.assertEqual(install.path_without(before, self.FOLDER), r"C:\Tools;%USERPROFILE%\bin")

    def test_taking_it_off_removes_each_time_it_stands_there(self):
        before = r"c:\users\someone\mdcopy\command\;C:\Tools;C:\Users\someone\mdcopy\command"
        self.assertEqual(install.path_without(before, self.FOLDER), r"C:\Tools")

    def test_taking_it_off_a_path_without_it_changes_nothing(self):
        before = r"C:\Tools;;D:\bin;"
        self.assertEqual(install.path_without(before, self.FOLDER), before)


class WhetherThisWindowKnowsTheCommand(unittest.TestCase):
    # A window keeps the path it was opened with. So the install's closing
    # words go by this window's own path, not by what this run changed: the
    # script run a second time in the window of the first still needs a new
    # one, and a window opened since needs none.
    FOLDER = r"C:\Users\someone\mdcopy\command"

    def test_on_the_users_path_but_not_on_this_windows_a_new_window_is_needed(self):
        this_windows = r"C:\Windows;C:\Tools"
        self.assertTrue(install.a_new_window_is_needed(True, this_windows, self.FOLDER))

    def test_a_window_that_has_the_folder_needs_no_new_one(self):
        # Told as Windows tells a folder: capitals and a closing backslash do not count.
        this_windows = "C:\\Windows;c:\\users\\someone\\MDCOPY\\command\;C:\\Tools"
        self.assertFalse(install.a_new_window_is_needed(True, this_windows, self.FOLDER))

    def test_where_the_command_is_not_put_on_the_path_no_window_will_know_it(self):
        # It is typed by its whole path, in any window.
        self.assertFalse(install.a_new_window_is_needed(False, r"C:\Windows", self.FOLDER))

    def test_a_window_with_no_path_at_all_needs_a_new_one(self):
        self.assertTrue(install.a_new_window_is_needed(True, "", self.FOLDER))
