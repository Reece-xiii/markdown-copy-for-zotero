"""`mdcopy doctor` says, at a glance, whether everything a long run needs is in place.

Each check is a row of three columns: "Ready", "Warning" or "Not ready";
what was checked; and what was found. What to do about anything that is not
ready stands under its row. The last line counts what is not ready and the
warnings. The command succeeds unless something is not ready.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

from mdcopy import marker_engine
from mdcopy.engine import GraphicsCard
from mdcopy.engine_process import EngineBroke
from tests.standins.terminal import screen
from tests.support import CommandTest

# Where the install script is: in the tool's own folder, the one that holds
# the `mdcopy` package.
INSTALL_SCRIPT = Path(marker_engine.__file__).resolve().parent.parent / "install.bat"
RUN_THE_INSTALL_AGAIN = [
    "           To put it right: run the install script again; it keeps what is in place",
    f"           {INSTALL_SCRIPT}",
]
CHOOSE_ANOTHER = '           To choose another: mdcopy settings library_folder "<folder>"'

GB = 2**30


def row(kind: str, checked: str, found: str = "") -> str:
    """A check's row as doctor prints it: the kind in 11 columns, what was checked in 16, what was found."""
    return f"{kind:<11}{checked:<16}{found}".rstrip()


def under(*lines: str) -> list[str]:
    """Lines as they stand under a row: beneath what was checked."""
    return [" " * 11 + line for line in lines]


def in_one_line(text: str) -> str:
    """The text with every run of spaces and line ends as one space: advice may be broken over lines."""
    return " ".join(text.split())


class DoctorTest(CommandTest):
    """A test of `doctor` on a computer with plenty of free memory and disk space, unless it says otherwise.

    How much is free is read through two measures of the tool's own, which a
    test puts fixed numbers in the place of, so that the tests do not
    depend on the computer they run on.
    """

    def setUp(self):
        super().setUp()
        self.free_memory = 12 * GB
        self.free_disk = 100 * GB
        self.measures = (
            mock.patch("mdcopy.doctor.free_memory_bytes", lambda: self.free_memory),
            mock.patch("mdcopy.doctor.free_disk_bytes", lambda folder: self.free_disk),
        )
        for patch in self.measures:
            patch.start()
            self.addCleanup(patch.stop)

    def assert_lines(self, report, *lines: str) -> None:
        """These lines stand in what doctor printed, one after the other."""
        printed = report.output.splitlines()
        self.assertIn(lines[0], printed, report.output)
        at = printed.index(lines[0])
        self.assertEqual(printed[at : at + len(lines)], list(lines), report.output)


class TheLayout(DoctorTest):
    def test_everything_in_place_is_a_row_for_each_check_and_one_line_at_the_end(self):
        self.library_folder.mkdir()

        report = self.mdcopy("doctor")

        self.assertEqual(
            report.output,
            "Ready      Settings file\n"
            "Ready      Zotero\n"
            f"Ready      Library folder  {self.library_folder}\n"
            "Ready      Engine          stand-in engine 1\n"
            "Ready      Model files\n"
            "Ready      Graphics card   stand-in card, 16.0 GB\n"
            "Ready      Memory          12.0 GB free\n"
            "Ready      Disk space      100.0 GB free\n"
            "\n"
            "All ready.\n",
        )
        self.assertEqual(report.exit_code, 0, report.text)

    def test_what_to_do_stands_under_its_row(self):
        self.library_folder.mkdir()
        address = self.an_address_where_nothing_answers()
        self.write_settings(library_folder=self.library_folder, zotero_address=address)
        self.free_memory = int(4.5 * GB)

        report = self.mdcopy("doctor")

        self.assertEqual(
            report.output,
            "Ready      Settings file\n"
            f"Not ready  Zotero          no answer at {address}\n"
            "           To put it right: open Zotero\n"
            "           To check its address: mdcopy settings zotero_address\n"
            f"Ready      Library folder  {self.library_folder}\n"
            "Ready      Engine          stand-in engine 1\n"
            "Ready      Model files\n"
            "Ready      Graphics card   stand-in card, 16.0 GB\n"
            "Warning    Memory          4.5 GB free; a long book can need 5.2 GB\n"
            "           To free some: close other large programs, or lower page_batch_size\n"
            "Ready      Disk space      100.0 GB free\n"
            "\n"
            "1 not ready, 1 warning.\n",
        )
        self.assertEqual(report.exit_code, 1, report.text)

    def test_in_a_terminal_window_the_wait_for_the_engine_shows_and_leaves_nothing_behind(self):
        # The real engine takes about half a minute to answer. In a terminal
        # window its row says so meanwhile, and is then written over.
        to_a_file = self.mdcopy("doctor")
        in_a_window = self.mdcopy("doctor", in_a_terminal_window=True)

        # A wait is said in one form everywhere: "About half a minute."
        waiting = "           Engine          asking it about itself. About half a minute."
        self.assertIn(waiting + "\r", in_a_window.output)
        self.assertEqual(screen(in_a_window.output), to_a_file.output.splitlines())
        self.assertNotIn("asking it", to_a_file.output)


class TheLastLine(DoctorTest):
    def test_everything_in_place(self):
        report = self.mdcopy("doctor")

        self.assertTrue(report.output.endswith("\n\nAll ready.\n"), report.output)
        self.assertEqual(report.exit_code, 0, report.text)

    def test_ready_with_a_warning_does_not_begin_with_not_ready(self):
        self.engine.graphics_card = None

        report = self.mdcopy("doctor")

        self.assertTrue(report.output.endswith("\n\nReady, with 1 warning.\n"), report.output)
        self.assertEqual(report.exit_code, 0, report.text)

    def test_ready_with_several_warnings(self):
        self.engine.graphics_card = None
        self.free_memory = GB

        report = self.mdcopy("doctor")

        self.assertTrue(report.output.endswith("\n\nReady, with 2 warnings.\n"), report.output)

    def test_one_thing_not_ready_and_no_warning(self):
        self.zotero.switched_off = True

        report = self.mdcopy("doctor")

        self.assertTrue(report.output.endswith("\n\n1 not ready.\n"), report.output)
        self.assertEqual(report.exit_code, 1, report.text)

    def test_what_is_not_ready_and_the_warnings_are_counted_apart(self):
        self.zotero.switched_off = True
        self.engine.graphics_card = None
        self.free_memory = GB

        report = self.mdcopy("doctor")

        self.assertTrue(report.output.endswith("\n\n1 not ready, 2 warnings.\n"), report.output)

    def test_several_things_not_ready_and_one_warning(self):
        self.zotero.switched_off = True
        self.engine = None  # the engine is not installed
        self.free_memory = GB

        report = self.mdcopy("doctor")

        self.assertTrue(report.output.endswith("\n\n2 not ready, 1 warning.\n"), report.output)


class TheSettingsFile(DoctorTest):
    def test_read_without_a_fault(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Settings file"))

    def test_no_settings_file_yet(self):
        self.settings_file.unlink()

        report = self.mdcopy("doctor")

        self.assert_lines(
            report, row("Ready", "Settings file", "none yet; every setting has its default")
        )

    def test_a_line_it_cannot_use_gives_the_file_the_line_and_what_to_do(self):
        self.settings_file.write_text("library folder = somewhere\n", encoding="utf-8")

        report = self.mdcopy("doctor")

        # Three lines under the row and no more: the next row follows them.
        self.assert_lines(
            report,
            row("Not ready", "Settings file", "a line cannot be used"),
            *under(
                str(self.settings_file),
                "Line 1: library folder = somewhere",
                "To put it right: correct or delete that line (name = value)",
            ),
            row("Ready", "Engine", "stand-in engine 1"),
        )
        # What depends on the settings is not checked.
        self.assertNotIn("Zotero", report.output)
        self.assertNotIn("Library folder", report.output)
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(report.exit_code, 1)
        self.assert_zotero_was_not_asked()

    def test_a_value_a_setting_cannot_have_says_what_it_can_be(self):
        self.settings_file.write_text(
            f"library_folder = {self.library_folder}\nmathematics_reading = maybe\n",
            encoding="utf-8",
        )

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Settings file", "a line cannot be used"),
            *under(
                str(self.settings_file),
                "Line 2: mathematics_reading = maybe",
                "To put it right: correct that line; it can be: off, on",
            ),
            row("Ready", "Engine", "stand-in engine 1"),
        )

    def test_a_setting_on_two_lines_says_which_and_what_to_do(self):
        self.settings_file.write_text(
            "page_batch_size = 50\nkeep_pictures = all\npage_batch_size = 80\n", encoding="utf-8"
        )

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Settings file", "a line cannot be used"),
            *under(
                str(self.settings_file),
                "Line 3: page_batch_size = 80",
                "To put it right: keep one line of the two (the other is line 1)",
            ),
            row("Ready", "Engine", "stand-in engine 1"),
        )

    def test_a_file_not_saved_as_utf_8_says_how_to_save_it(self):
        # As Notepad once saved a file with an accented letter in it.
        self.settings_file.write_bytes("library_folder = D:\\Caf\u00e9\n".encode("latin-1"))

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Settings file", "not saved as UTF-8"),
            *under(
                str(self.settings_file),
                "To put it right: save it in Notepad with the encoding UTF-8",
            ),
            row("Ready", "Engine", "stand-in engine 1"),
        )
        self.assertEqual(report.exit_code, 1)


class TheLibraryFolder(DoctorTest):
    def test_there_and_can_be_written_to(self):
        self.library_folder.mkdir()

        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Library folder", str(self.library_folder)))
        self.assertEqual(report.exit_code, 0, report.text)
        # The file written to see that it can be is gone again.
        self.assertEqual(list(self.library_folder.iterdir()), [])

    def test_not_set(self):
        self.write_settings(zotero_address=self.zotero.address)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Library folder", "not set"),
            '           To set it: mdcopy settings library_folder "<folder>"',
        )
        self.assertEqual(report.exit_code, 1)

    def test_not_there_yet_but_can_be_made(self):
        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Ready", "Library folder", f"{self.library_folder} (made at the first conversion)"),
        )
        self.assertEqual(report.exit_code, 0, report.text)
        self.assertFalse(self.library_folder.exists())

    def test_not_there_and_cannot_be_made(self):
        in_the_way = self.temp / "a file"
        in_the_way.write_text("not a folder", encoding="utf-8")
        library_folder = in_the_way / "library"
        self.write_settings(library_folder=library_folder, zotero_address=self.zotero.address)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Library folder", "not there, and cannot be made"),
            *under(str(library_folder), f"{in_the_way} is a file, not a folder"),
            CHOOSE_ANOTHER,
        )
        self.assertEqual(report.exit_code, 1)

    def test_a_file_in_its_place(self):
        self.library_folder.write_text("not a folder", encoding="utf-8")

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Library folder", "a file, not a folder"),
            *under(str(self.library_folder)),
            CHOOSE_ANOTHER,
        )
        self.assertEqual(report.exit_code, 1)

    def test_cannot_be_written_to(self):
        self.library_folder.mkdir()
        # As in a folder the user's account may only read: the tool cannot
        # make a file there. (Windows offers no simple way to make one in a test.)
        refused = PermissionError(13, "Access is denied")
        with mock.patch("tempfile.TemporaryFile", side_effect=refused):
            report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Library folder", "cannot be written to"),
            *under(str(self.library_folder), "Access is denied"),
            CHOOSE_ANOTHER,
        )
        self.assertEqual(report.exit_code, 1)

    @unittest.skipUnless(sys.platform == "win32", "Windows' limit on the length of a path")
    def test_a_path_long_enough_for_a_kept_pictures_path_to_pass_windows_limit(self):
        # 116 characters: a copy's name of 120 characters brings a path to
        # 237, and a kept picture's, in the copy's subfolder, to 260, which
        # is past Windows' limit.
        library_folder = self.temp / ("x" * (116 - len(str(self.temp)) - 1))
        self.assertEqual(len(str(library_folder)), 116)
        self.write_settings(library_folder=library_folder, zotero_address=self.zotero.address)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Warning", "Path length", "116 characters; a kept picture's path can reach 260"),
            *under(
                "Many Windows programs cannot open a path of 260 characters or more.",
                "A library folder whose path is 115 characters or shorter is safe.",
                'To choose another: mdcopy settings library_folder "<folder>"',
            ),
        )
        self.assertEqual(report.exit_code, 0, report.text)

    @unittest.skipUnless(sys.platform == "win32", "Windows' limit on the length of a path")
    def test_a_path_long_enough_for_a_copys_path_to_pass_windows_limit(self):
        library_folder = self.temp / ("x" * (139 - len(str(self.temp)) - 1))
        self.assertEqual(len(str(library_folder)), 139)
        self.write_settings(library_folder=library_folder, zotero_address=self.zotero.address)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report, row("Warning", "Path length", "139 characters; a Markdown copy's path can reach 260")
        )

    @unittest.skipUnless(sys.platform == "win32", "Windows' limit on the length of a path")
    def test_a_folder_typed_as_a_short_way_is_measured_as_its_full_path(self):
        # A line typed into the settings file by hand, a way from the folder
        # the command is started in. (The settings are read so: see
        # `settings._a_folder`.)
        start = self.temp / ("x" * (101 - len(str(self.temp)) - 1))
        start.mkdir()
        self.write_settings(library_folder="library-folder", zotero_address=self.zotero.address)

        with mock.patch("os.getcwd", return_value=str(start)):
            report = self.mdcopy("doctor")

        self.assertIn(row("Warning", "Path length", "116 characters;"), report.output)

    def test_a_path_one_character_shorter_draws_no_warning(self):
        library_folder = self.temp / ("x" * (115 - len(str(self.temp)) - 1))
        self.assertEqual(len(str(library_folder)), 115)
        self.write_settings(library_folder=library_folder, zotero_address=self.zotero.address)

        report = self.mdcopy("doctor")

        self.assertNotIn("Path length", report.output)


class TheEngine(DoctorTest):
    def test_installed_at_the_pinned_version(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Engine", "stand-in engine 1"))

    def test_not_installed(self):
        self.engine = None  # what `main` passes when Marker cannot be imported

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Engine", "Marker 1.10.2 (Surya 0.17.1) is not installed"),
            *under("PDFs cannot be converted; EPUBs still can."),
            *RUN_THE_INSTALL_AGAIN,
        )
        self.assertNotIn("requirements", report.output)
        # Without the engine there is nothing to say about its model files or the card.
        self.assertNotIn("Model files", report.output)
        self.assertNotIn("Graphics card", report.output)
        self.assertEqual(report.exit_code, 1)

    def test_an_engine_that_breaks_when_asked_about_itself(self):
        # As when PyTorch cannot start in the engine's own process.
        broke = EngineBroke("OSError: a library of PyTorch could not be loaded")
        with mock.patch.object(self.engine, "describe", side_effect=broke):
            report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Engine", "installed, but broke when asked about itself"),
            *under("OSError: a library of PyTorch could not be loaded"),
            *RUN_THE_INSTALL_AGAIN,
        )
        self.assertNotIn("Traceback", report.text)
        # The checks after it still run.
        self.assert_lines(report, row("Ready", "Memory", "12.0 GB free"))
        self.assertEqual(report.exit_code, 1)

    def test_installed_at_another_version(self):
        self.engine.version = "2"

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Warning", "Engine", "stand-in engine 2; the tool is made for 1"),
            *under("It may read differently, or fail."),
            *RUN_THE_INSTALL_AGAIN,
        )
        self.assertEqual(report.exit_code, 0, report.text)

    def test_model_files_present(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Model files"))

    def test_model_files_not_there_says_how_large_the_first_download_is(self):
        self.engine.model_files_present = False
        self.engine.first_download_gb = 2.5

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Warning", "Model files", "not there yet; 2.5 GB to fetch"),
            *under("The first PDF conversion fetches them before it converts anything."),
        )
        self.assertEqual(report.exit_code, 0, report.text)

    def test_a_graphics_card_and_its_video_memory(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Graphics card", "stand-in card, 16.0 GB"))

    def test_a_graphics_card_that_shares_the_computers_memory(self):
        self.engine.graphics_card = GraphicsCard("stand-in chip", None)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report, row("Ready", "Graphics card", "stand-in chip, shares the computer's memory")
        )

    def test_no_graphics_card(self):
        self.engine.graphics_card = None

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            # The engine says whether it can use a card, not whether one is there.
            row("Warning", "Graphics card", "not in use"),
            *under(
                "Without one a page takes about 4 minutes, not 5 to 10 seconds.",
                "To use one: run the install script again",
            ),
        )
        self.assertEqual(report.exit_code, 0, report.text)

    def test_the_engine_is_let_go_of_and_not_loaded(self):
        self.mdcopy("doctor")

        self.assertEqual(self.engine.loads, 0)
        self.assertFalse(self.engine.loaded)
        self.assertTrue(self.engine.closed)

    def test_the_pinned_version_is_the_one_the_requirements_install(self):
        pins = (Path(__file__).parents[1] / "requirements" / "engine.txt").read_text(
            encoding="utf-8"
        )
        self.assertIn(f"marker-pdf=={marker_engine.MARKER_PINNED}\n", pins)
        self.assertIn(f"surya-ocr=={marker_engine.SURYA_PINNED}\n", pins)


class MemoryAndDiskSpace(DoctorTest):
    def test_enough_free_memory(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Memory", "12.0 GB free"))

    def test_too_little_free_memory_for_a_long_run(self):
        self.free_memory = 5 * GB  # less than the 5.2 GB a long book took

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Warning", "Memory", "5.0 GB free; a long book can need 5.2 GB"),
            *under("To free some: close other large programs, or lower page_batch_size"),
        )
        self.assertEqual(report.exit_code, 0, report.text)

    def test_free_memory_that_cannot_be_measured(self):
        self.free_memory = None

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Warning", "Memory", "could not be measured; a long book can need 5.2 GB"),
        )

    def test_enough_free_disk_space(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Disk space", "100.0 GB free"))

    def test_too_little_free_disk_space(self):
        self.free_disk = GB // 2

        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Warning", "Disk space", "0.5 GB free; a long run needs 1.0 GB"))
        self.assertIn(
            "To put it right: make room on the drive that holds the library folder and the "
            "tool's own files",
            in_one_line(report.output),
        )
        self.assertEqual(report.exit_code, 0, report.text)

    def test_room_for_the_model_files_is_counted_when_they_are_not_there(self):
        self.engine.model_files_present = False
        self.engine.first_download_gb = 3.3
        self.engine.model_files_folder = self.temp / "models"
        self.free_disk = 4 * GB

        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Warning", "Disk space", "4.0 GB free; a long run needs 4.3 GB"))
        self.assertIn(
            "To put it right: make room on the drive that holds the library folder, the tool's "
            "own files and the engine's model files",
            in_one_line(report.output),
        )

    def test_the_computers_own_measures(self):
        # The real measures, not fixed numbers: they give a figure, or say why not.
        for patch in self.measures:
            patch.stop()

        report = self.mdcopy("doctor")

        self.assertRegex(report.output, r"Memory          (\d+\.\d GB free|could not be measured)")
        self.assertRegex(report.output, r"Disk space      \d+\.\d GB free")


class Zotero(DoctorTest):
    def test_zotero_running_with_its_local_service_on(self):
        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Ready", "Zotero"))
        self.assertEqual(report.exit_code, 0, report.text)

    def test_its_local_service_switched_off_names_the_setting_to_tick(self):
        self.zotero.switched_off = True

        report = self.mdcopy("doctor")

        self.assert_lines(report, row("Not ready", "Zotero", "its local service is switched off"))
        self.assertIn(
            "To switch it on: in Zotero's settings, under Advanced, tick \"Allow other "
            "applications on this computer to communicate with Zotero\"",
            in_one_line(report.output),
        )
        self.assertEqual(report.exit_code, 1)

    def test_zotero_not_running(self):
        address = self.an_address_where_nothing_answers()
        self.write_settings(library_folder=self.library_folder, zotero_address=address)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Zotero", f"no answer at {address}"),
            *under(
                "To put it right: open Zotero",
                "To check its address: mdcopy settings zotero_address",
            ),
        )
        self.assertEqual(report.exit_code, 1)

    def test_a_refusal_for_another_reason_is_quoted(self):
        # An address where a web service answers, but not Zotero's local service.
        address = self.zotero.address + "/elsewhere"
        self.write_settings(library_folder=self.library_folder, zotero_address=address)

        report = self.mdcopy("doctor")

        self.assert_lines(
            report,
            row("Not ready", "Zotero", "refused the request (404: Not found)"),
            *under("To check its address: mdcopy settings zotero_address"),
        )
        self.assertEqual(report.exit_code, 1)

    def test_only_reading_requests_are_sent(self):
        self.mdcopy("doctor")

        self.assertTrue(self.zotero.requests)
        self.assertEqual({method for method, _ in self.zotero.requests}, {"GET"})

    def test_no_row_is_wider_than_a_narrow_window_but_for_a_path(self):
        # Advice is broken over lines by the tool, so that it stays under what it is about.
        self.zotero.switched_off = True
        self.engine.graphics_card = None
        self.free_disk = GB // 2

        report = self.mdcopy("doctor")

        for line in report.output.splitlines():
            if str(self.temp) not in line:
                self.assertLessEqual(len(line), 79, line)
