"""`mdcopy settings`: the defaults for new copies, shown and changed one at a time.

The settings are defaults for copies made from now on. A change leaves the
copies already made as they are; each copy's header records how it was made.
"""

from pathlib import Path

from tests.standins import made_up_library as made_up
from tests.support import CommandTest

EVERY_SETTING = (
    "library_folder",
    "keep_pictures",
    "mathematics_reading",
    "reading_mode",
    "page_batch_size",
    "minutes_before_a_skip",
    "low_video_memory",
    "margin_sides",
    "margin_top",
    "margin_bottom",
    "zotero_address",
)


class ListingTheSettings(CommandTest):
    def test_each_setting_has_a_row_with_its_value_and_what_it_can_be_where_that_is_short(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
            page_batch_size=50,
        )

        report = self.mdcopy("settings")

        self.assertEqual(report.exit_code, 0, report.text)
        # Everything it prints. What a setting does is one step away.
        self.assertEqual(
            report.output,
            f"Settings file: {self.settings_file}\n"
            "\n"
            "Setting                 Value           Can be\n"
            f"library_folder          {self.library_folder}\n"
            "keep_pictures           off             off, on\n"
            "mathematics_reading     off             off, on\n"
            "reading_mode            forced OCR on   forced OCR on, balanced mode\n"
            "page_batch_size         50              a whole number of pages, 1 or more\n"
            "minutes_before_a_skip   15              a whole number of minutes, 5 or more\n"
            "low_video_memory        off             off, on\n"
            "margin_sides            8%              a whole number from 0% to 25%\n"
            "margin_top              0%              a whole number from 0% to 25%\n"
            "margin_bottom           0%              a whole number from 0% to 25%\n"
            f"zotero_address          {self.zotero.address}\n"
            "\n"
            "  To see what a setting does: mdcopy settings <name>\n"
            "  To change one: mdcopy settings <name> <value>\n",
        )


class OneSettingExplained(CommandTest):
    def explained(self, name: str) -> str:
        """What `mdcopy settings <name>` prints, its lines joined: an explanation is broken to fit."""
        report = self.mdcopy("settings", name)
        self.assertEqual(report.exit_code, 0, report.text)
        return " ".join(report.output.split())

    def test_a_name_alone_shows_that_setting_and_changes_nothing(self):
        before = self.settings_file.read_bytes()

        report = self.mdcopy("settings", "minutes_before_a_skip")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            report.output,
            "minutes_before_a_skip = 15\n"
            "  Can be: a whole number of minutes, 5 or more. Default: 15.\n"
            "  How long the engine may report no progress on a file before the file is\n"
            "  skipped and the run goes on. It is 5 or more because the engine can be silent\n"
            "  for nearly 3 minutes while it is still working.\n"
            "  To change it: mdcopy settings minutes_before_a_skip <value>\n",
        )
        self.assertEqual(self.settings_file.read_bytes(), before)

    def test_every_setting_can_be_asked_about_and_no_line_is_longer_than_a_window(self):
        for name in EVERY_SETTING:
            with self.subTest(name=name):
                report = self.mdcopy("settings", name)

                self.assertEqual(report.exit_code, 0, report.text)
                self.assertIn("  Can be: ", report.output)
                self.assertIn("Default: ", report.output)
                for line in report.output.splitlines()[1:]:
                    self.assertLessEqual(len(line), 79, line)

    def test_the_explanation_of_mathematics_reading_says_what_it_covers(self):
        explained = self.explained("mathematics_reading")

        self.assertIn("formulas inside lines of text", explained)
        self.assertIn("Display formulas are always written as LaTeX", explained)

    def test_the_side_margin_says_what_is_left_out(self):
        report = self.mdcopy("settings", "margin_sides")

        self.assertEqual(
            report.output,
            "margin_sides = 8%\n"
            "  Can be: a whole number from 0% to 25%. Default: 8%.\n"
            "  Text of a PDF page lying wholly within this percent of the page's width from\n"
            "  its left or right edge is left out of the Markdown copy, such as a stamp\n"
            "  printed down the side. 0 turns this setting off.\n"
            "  To change it: mdcopy settings margin_sides <value>\n",
        )

    def test_the_margins_at_the_top_and_the_bottom_say_that_they_come_after_running_headers(self):
        for name, edge in (("margin_top", "top"), ("margin_bottom", "bottom")):
            with self.subTest(name=name):
                explained = self.explained(name)

                self.assertEqual(
                    explained,
                    f"{name} = 0% Can be: a whole number from 0% to 25%. Default: 0%. "
                    "Text of a PDF page lying wholly within this percent of the page's height "
                    f"from its {edge} edge is left out of the Markdown copy. "
                    "Running headers and footers are left out already. "
                    "This is for anything else at that edge. 0 turns this setting off. "
                    f"To change it: mdcopy settings {name} <value>",
                )

    def test_the_value_shown_is_the_one_in_force(self):
        self.mdcopy("settings", "keep_pictures", "on")

        self.assertTrue(self.explained("keep_pictures").startswith("keep_pictures = on "))

    def test_a_name_it_does_not_know_is_refused_and_told_where_the_settings_are(self):
        report = self.mdcopy("settings", "maths")

        self.assertNotEqual(report.exit_code, 0)
        self.assertEqual(
            report.errors,
            'There is no setting called "maths".\n  To see the settings: mdcopy settings\n',
        )


class AMarginWrittenByHandInTheSettingsFile(CommandTest):
    def write_by_hand(self, line: str) -> None:
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\n"
            f"zotero_address = {self.zotero.address}\n"
            f"{line}\n",
            encoding="utf-8",
        )

    def test_with_a_percent_sign_is_read_as_the_number(self):
        self.write_by_hand("margin_sides = 5%")

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("  margin_sides          5%\n", report.output)
        (asked,) = self.engine.asked
        self.assertEqual(asked.how.margin_sides, 5)
        # The copy's header keeps the plain number.
        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["margin_sides"], 5)
        # And the line of the file is left as it was written.
        self.assertIn("margin_sides = 5%\n", self.settings_file.read_text(encoding="utf-8"))

    def test_beyond_what_a_margin_can_be_stops_the_command_and_says_what_it_can_be(self):
        self.write_by_hand("margin_top = 30%")

        report = self.mdcopy("settings")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("Line 3: margin_top = 30%", report.errors)
        self.assertIn("it can be: a whole number from 0% to 25%", report.errors)


class ListingWithOrWithoutAFile(CommandTest):
    def test_it_works_with_zotero_closed(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.an_address_where_nothing_answers(),
        )

        report = self.mdcopy("settings")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assert_zotero_was_not_asked()

    def test_without_a_settings_file_every_setting_is_listed_at_its_default(self):
        self.settings_file.unlink()

        report = self.mdcopy("settings")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("library_folder          (not set)\n", report.output)
        self.assertIn("zotero_address          http://localhost:23119\n", report.output)

    def test_a_settings_file_the_tool_cannot_read_stops_the_command_and_names_the_line(self):
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\nmathematics_reading = maybe\n",
            encoding="utf-8",
        )

        report = self.mdcopy("settings")

        self.assertNotEqual(report.exit_code, 0)
        self.assertEqual(
            report.errors,
            "The settings file has a line the tool cannot use.\n"
            f"  {self.settings_file}\n"
            "  Line 2: mathematics_reading = maybe\n"
            "  To put it right: correct that line; it can be: off, on\n",
        )
        self.assertEqual(report.output, "")

    def test_keep_pictures_all_is_no_value_of_it(self):
        # "all" was the wrong name for "on", and nothing reads it (the user,
        # 11 December 2026): a file that still says it is a line the tool
        # cannot use, like any other.
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\nkeep_pictures = all\n", encoding="utf-8"
        )

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("  Line 2: keep_pictures = all\n", report.errors)
        self.assertIn("it can be: off, on\n", report.errors)
        self.assertEqual(self.engine.asked, [])


class ChangingASetting(CommandTest):
    def test_a_name_and_a_value_change_that_one_setting_and_leave_the_other_lines_as_they_were(self):
        before = self.settings_file.read_text(encoding="utf-8")

        report = self.mdcopy("settings", "mathematics_reading", "on")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual(
            self.settings_file.read_text(encoding="utf-8"), before + "mathematics_reading = on\n"
        )
        self.assertIn("mathematics_reading     on ", self.mdcopy("settings").output)

    def test_a_setting_already_in_the_file_is_changed_on_its_own_line(self):
        self.write_settings(
            page_batch_size=50,
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
        )

        self.mdcopy("settings", "page_batch_size", "80")

        self.assertEqual(
            self.settings_file.read_text(encoding="utf-8").splitlines(),
            [
                "page_batch_size = 80",
                f"library_folder = {self.library_folder}",
                f"zotero_address = {self.zotero.address}",
            ],
        )

    def test_each_setting_can_be_changed(self):
        for name, value in (
            ("keep_pictures", "on"),
            ("mathematics_reading", "on"),
            ("reading_mode", "balanced mode"),
            ("page_batch_size", "40"),
            ("minutes_before_a_skip", "30"),
            ("low_video_memory", "on"),
            ("margin_sides", "5"),
            ("margin_top", "4"),
            ("margin_bottom", "25"),
            ("zotero_address", "http://localhost:23120"),
            ("library_folder", str(self.temp / "another folder")),
        ):
            with self.subTest(name=name):
                report = self.mdcopy("settings", name, value)

                self.assertEqual(report.exit_code, 0, report.text)
                self.assertIn(f"{name} = {value}\n", self.settings_file.read_text(encoding="utf-8"))

    def test_a_margin_is_typed_with_or_without_its_percent_sign_and_shown_with_it(self):
        for typed in ("5", "5%"):
            with self.subTest(typed=typed):
                report = self.mdcopy("settings", "margin_sides", typed)

                self.assertEqual(report.exit_code, 0, report.text)
                self.assertEqual(
                    report.output, "margin_sides = 5%\nFor Markdown copies made from now on.\n"
                )
                # The settings file keeps the plain number.
                self.assertIn(
                    "margin_sides = 5\n", self.settings_file.read_text(encoding="utf-8")
                )
                self.assertIn("margin_sides            5%              a whole number from 0% to 25%\n", self.mdcopy("settings").output)
                self.assertTrue(
                    self.mdcopy("settings", "margin_sides").output.startswith("margin_sides = 5%\n")
                )
                self.mdcopy("settings", "margin_sides", "8")

    def test_a_value_it_does_not_understand_is_refused_with_the_values_allowed(self):
        before = self.settings_file.read_bytes()
        for name, value, allowed in (
            ("mathematics_reading", "yes", "off, on"),
            ("keep_pictures", "all", "off, on"),
            ("low_video_memory", "maybe", "off, on"),
            ("page_batch_size", "0", "a whole number of pages, 1 or more"),
            ("minutes_before_a_skip", "ten", "a whole number of minutes, 5 or more"),
            ("minutes_before_a_skip", "4", "a whole number of minutes, 5 or more"),
            ("zotero_address", "localhost:23119", "a web address"),
            ("margin_sides", "26", "It can be: a whole number from 0% to 25%."),
            ("margin_sides", "26%", "It can be: a whole number from 0% to 25%."),
            ("margin_top", "-1", "It can be: a whole number from 0% to 25%."),
            ("margin_bottom", "2.5", "It can be: a whole number from 0% to 25%."),
            ("margin_bottom", "%", "It can be: a whole number from 0% to 25%."),
            ("margin_top", "8 percent", "It can be: a whole number from 0% to 25%."),
        ):
            with self.subTest(name=name):
                report = self.mdcopy("settings", name, value)

                self.assertNotEqual(report.exit_code, 0)
                self.assertIn(f'{name} cannot be "{value}"', report.errors)
                self.assertIn(allowed, report.errors)
                self.assertNotIn("Traceback", report.text)
                self.assertEqual(self.settings_file.read_bytes(), before)

    def test_a_name_it_does_not_know_is_refused_with_the_names_there_are(self):
        before = self.settings_file.read_bytes()

        report = self.mdcopy("settings", "maths", "on")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn('no setting called "maths"', report.errors)
        self.assertIn("To see the settings: mdcopy settings\n", report.errors)
        self.assertEqual(self.settings_file.read_bytes(), before)

    def test_a_change_is_refused_while_another_line_of_the_file_cannot_be_read(self):
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\nzotero adress\n", encoding="utf-8"
        )
        before = self.settings_file.read_bytes()

        report = self.mdcopy("settings", "mathematics_reading", "on")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("Line 2: zotero adress", report.errors)
        self.assertEqual(self.settings_file.read_bytes(), before)

    def test_a_setting_on_two_lines_stops_the_command_and_names_both(self):
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\n"
            "mathematics_reading = on\n"
            "mathematics_reading = off\n",
            encoding="utf-8",
        )

        report = self.mdcopy("settings")

        self.assertNotEqual(report.exit_code, 0)
        self.assertIn("Line 3: mathematics_reading = off", report.errors)
        self.assertIn("To put it right: keep one line of the two (the other is line 2)\n", report.errors)

    def test_a_change_leaves_blank_lines_and_spacing_elsewhere_in_the_file_as_they_were(self):
        by_hand = f"library_folder = {self.library_folder}\n\n  zotero_address = {self.zotero.address}\n"
        self.settings_file.write_text(by_hand, encoding="utf-8")

        self.mdcopy("settings", "mathematics_reading", "on")

        self.assertEqual(
            self.settings_file.read_text(encoding="utf-8"), by_hand + "mathematics_reading = on\n"
        )

    def test_a_setting_with_nothing_after_its_equals_sign_stops_the_command_and_is_named(self):
        for name in ("page_batch_size", "zotero_address", "mathematics_reading"):
            with self.subTest(name=name):
                self.settings_file.write_text(
                    f"library_folder = {self.library_folder}\n{name} =\n", encoding="utf-8"
                )

                report = self.mdcopy("settings")

                self.assertNotEqual(report.exit_code, 0)
                self.assertIn(f"Line 2: {name} =", report.errors)

    def test_without_a_settings_file_a_change_makes_one(self):
        self.settings_file.unlink()

        self.mdcopy("settings", "keep_pictures", "on")

        self.assertEqual(self.settings_file.read_text(encoding="utf-8"), "keep_pictures = on\n")

    def test_it_works_with_zotero_closed(self):
        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.an_address_where_nothing_answers(),
        )

        report = self.mdcopy("settings", "low_video_memory", "on")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assert_zotero_was_not_asked()


class ACopyAlreadyMade(CommandTest):
    def setUp(self):
        super().setUp()
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)
        self.copy = self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)
        self.before = self.copy.read_bytes()
        self.engine.asked.clear()

    def test_a_change_of_setting_says_that_it_is_for_copies_made_from_now_on(self):
        report = self.mdcopy("settings", "mathematics_reading", "on")

        self.assertEqual(
            report.output, "mathematics_reading = on\nFor Markdown copies made from now on.\n"
        )

    def test_after_any_change_of_setting_convert_reports_it_up_to_date_and_leaves_it_alone(self):
        for name, value in (
            ("keep_pictures", "on"),
            ("mathematics_reading", "on"),
            ("page_batch_size", "2"),
            ("minutes_before_a_skip", "30"),
            ("low_video_memory", "on"),
            ("margin_sides", "5"),
            ("margin_top", "5"),
            ("margin_bottom", "5"),
        ):
            with self.subTest(name=name):
                self.mdcopy("settings", name, value)

                report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

                self.assertEqual(report.exit_code, 0, report.text)
                self.assertIn("1 already converted.\n", self.final_report(report))
                self.assertEqual(self.copy.read_bytes(), self.before)
                self.assertEqual(self.engine.asked, [])

    def test_changing_the_library_folder_moves_and_copies_nothing(self):
        new_folder = self.temp / "new library folder"
        before = sorted(entry.name for entry in self.library_folder.iterdir())

        report = self.mdcopy("settings", "library_folder", str(new_folder))

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertIn("Nothing was moved or copied", report.output)
        self.assertFalse(new_folder.exists())
        self.assertEqual(sorted(entry.name for entry in self.library_folder.iterdir()), before)
        self.assertEqual(self.copy.read_bytes(), self.before)

    def test_a_library_folder_typed_as_a_short_way_from_here_is_kept_as_its_full_path(self):
        # Nothing is made there: the tool writes into the folder only when it converts.
        self.mdcopy("settings", "library_folder", "copies")

        self.assertIn(
            f"library_folder = {Path.cwd() / 'copies'}\n",
            self.settings_file.read_text(encoding="utf-8"),
        )


class HowACopyWasMade(CommandTest):
    def header_of(self, attachment_key: str) -> dict:
        header, _ = self.header_and_body(self.copy_of(attachment_key))
        return header

    def test_a_copy_made_with_the_defaults_says_so_in_its_header(self):
        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        header = self.header_of(made_up.ALMANAC_ATTACHMENT_KEY)
        self.assertEqual(header["reading_mode"], "forced OCR on")
        self.assertEqual(header["mathematics_reading"], "off")
        self.assertEqual(header["keep_pictures"], "off")
        self.assertEqual(header["page_batch_size"], 100)
        self.assertEqual(header["low_video_memory"], "off")
        # The margins, in percent of the page: numbers.
        self.assertEqual(header["margin_sides"], 8)
        self.assertEqual(header["margin_top"], 0)
        self.assertEqual(header["margin_bottom"], 0)

    def test_a_copy_made_after_a_change_of_setting_records_the_values_in_force(self):
        self.mdcopy("settings", "mathematics_reading", "on")
        self.mdcopy("settings", "keep_pictures", "on")
        self.mdcopy("settings", "page_batch_size", "40")
        self.mdcopy("settings", "low_video_memory", "on")
        self.mdcopy("settings", "margin_sides", "5")
        self.mdcopy("settings", "margin_top", "3")
        self.mdcopy("settings", "margin_bottom", "10")

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        header = self.header_of(made_up.ALMANAC_ATTACHMENT_KEY)
        self.assertEqual(header["mathematics_reading"], "on")
        self.assertEqual(header["keep_pictures"], "on")
        self.assertEqual(header["page_batch_size"], 40)
        self.assertEqual(header["low_video_memory"], "on")
        self.assertEqual(header["margin_sides"], 5)
        self.assertEqual(header["margin_top"], 3)
        self.assertEqual(header["margin_bottom"], 10)

    def test_the_index_records_them_too(self):
        self.mdcopy("settings", "mathematics_reading", "on")

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        (line,) = self.index()
        self.assertEqual(line["mathematics_reading"], "on")
        self.assertEqual(line["page_batch_size"], 100)
        self.assertEqual(line["margin_sides"], 8)


class ValuesForOneRun(CommandTest):
    def test_mathematics_reading_given_for_one_run_reaches_the_engine_and_the_header(self):
        before = self.settings_file.read_bytes()

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--mathematics-reading", "on")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual([asked.how.mathematics_reading for asked in self.engine.asked], [True])
        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["mathematics_reading"], "on")
        self.assertEqual(self.settings_file.read_bytes(), before)

    def test_pictures_given_for_one_run_reach_the_engine_and_the_header(self):
        before = self.settings_file.read_bytes()

        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--keep-pictures", "on")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual([asked.how.keep_pictures for asked in self.engine.asked], [True])
        header, _ = self.header_and_body(self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY))
        self.assertEqual(header["keep_pictures"], "on")
        self.assertEqual(self.settings_file.read_bytes(), before)

    def test_a_value_for_one_run_takes_the_place_of_the_setting_for_that_run_only(self):
        self.mdcopy("settings", "mathematics_reading", "on")
        self.mdcopy("settings", "keep_pictures", "on")

        self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            "--mathematics-reading",
            "off",
            "--keep-pictures",
            "off",
        )
        self.mdcopy("convert", made_up.LIGHTS_CITATION_KEY)

        first, then = self.engine.asked[0].how, self.engine.asked[-1].how
        self.assertEqual((first.mathematics_reading, first.keep_pictures), (False, False))
        self.assertEqual((then.mathematics_reading, then.keep_pictures), (True, True))
        self.assertIn("mathematics_reading     on ", self.mdcopy("settings").output)

    def test_without_a_value_for_the_run_the_engine_is_told_the_settings(self):
        self.mdcopy("settings", "low_video_memory", "on")
        self.mdcopy("settings", "mathematics_reading", "on")

        self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY)

        (asked,) = self.engine.asked
        self.assertTrue(asked.how.low_video_memory)
        self.assertTrue(asked.how.mathematics_reading)
        self.assertFalse(asked.how.keep_pictures)
        self.assertEqual(
            (asked.how.margin_sides, asked.how.margin_top, asked.how.margin_bottom), (8, 0, 0)
        )

    def test_capital_letters_do_not_count_in_a_value_for_one_run(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--keep-pictures", "On")

        self.assertEqual(report.exit_code, 0, report.text)
        self.assertEqual([asked.how.keep_pictures for asked in self.engine.asked], [True])

    def test_a_value_it_does_not_understand_is_refused_with_the_values_allowed(self):
        report = self.mdcopy("convert", made_up.ALMANAC_CITATION_KEY, "--mathematics-reading", "yes")

        self.assertNotEqual(report.exit_code, 0)
        # The first line is the complaint itself, in Python's words; the
        # second says where every option is explained. Python words the
        # complaint differently from one version to another, with the values
        # in quotation marks or without, so only the two values are looked
        # for, each as a word.
        complaint, where_the_options_are = report.errors.strip().splitlines()
        self.assertRegex(complaint, r"\boff\b")
        self.assertRegex(complaint, r"\bon\b")
        self.assertEqual(where_the_options_are, "  To see every option: mdcopy convert --help")
        self.assertEqual(self.engine.asked, [])
        self.assertEqual(self.copies(), [])

    def test_the_log_of_the_run_records_the_values_given_for_it(self):
        self.mdcopy(
            "convert",
            made_up.ALMANAC_CITATION_KEY,
            "--mathematics-reading",
            "on",
            "--keep-pictures",
            "on",
        )

        (log,) = (self.data_folder / "logs").glob("*.log")
        self.assertIn(
            "and mathematics reading on for this run, and keep pictures on for this run",
            log.read_text(encoding="utf-8"),
        )
