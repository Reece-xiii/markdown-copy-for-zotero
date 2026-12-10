"""The tool data folder comes from the operating system, and the command starts as a user starts it."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.standins import made_up_library as made_up
from tests.support import CommandTest

PROJECT_FOLDER = Path(__file__).resolve().parent.parent


class TheToolDataFolder(CommandTest):
    @unittest.skipUnless(sys.platform == "win32", "the per-user place tested here is the Windows one")
    def test_the_settings_are_read_from_the_per_user_place_windows_provides(self):
        # No folder is named for the tool; Windows says where per-user files go.
        per_user_place = self.temp / "AppData" / "Local"
        (per_user_place / "mdcopy").mkdir(parents=True)
        (per_user_place / "mdcopy" / "settings.txt").write_text(
            f"library_folder = {self.library_folder}\nzotero_address = {self.zotero.address}\n",
            encoding="utf-8",
        )

        report = self.mdcopy(
            "convert", made_up.ALMANAC_CITATION_KEY, environ={"LOCALAPPDATA": str(per_user_place)}
        )

        self.assertEqual(report.exit_code, 0, report.text)
        self.copy_of(made_up.ALMANAC_ATTACHMENT_KEY)

    @unittest.skipUnless(sys.platform == "win32", "the per-user place tested here is the Windows one")
    def test_the_catalogue_and_the_logs_are_kept_in_the_per_user_place_windows_provides(self):
        per_user_place = self.temp / "AppData" / "Local"
        (per_user_place / "mdcopy").mkdir(parents=True)
        (per_user_place / "mdcopy" / "settings.txt").write_text(
            f"library_folder = {self.library_folder}\nzotero_address = {self.zotero.address}\n",
            encoding="utf-8",
        )

        self.mdcopy(
            "convert", made_up.ALMANAC_CITATION_KEY, environ={"LOCALAPPDATA": str(per_user_place)}
        )

        self.assertTrue((per_user_place / "mdcopy" / "catalogue.sqlite").is_file())
        self.assertEqual(len(list((per_user_place / "mdcopy" / "logs").glob("*.log"))), 1)
        self.assert_the_library_folder_holds_only_what_belongs_there()


class TheCommandAsAUserStartsIt(CommandTest):
    def start(self, *arguments: str) -> subprocess.CompletedProcess:
        """Start the tool as its own program, the way the `mdcopy` command will."""
        return subprocess.run(
            [sys.executable, "-m", "mdcopy", *arguments],
            cwd=PROJECT_FOLDER,
            env={**os.environ, "MDCOPY_DATA_DIR": str(self.data_folder)},
            capture_output=True,
            timeout=60,
        )

    def test_asking_for_help_lists_the_convert_command(self):
        finished = self.start("--help")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn(b"convert", finished.stdout)

    def test_without_the_engine_installed_convert_of_a_pdf_says_so_and_converts_nothing(self):
        # Started as the `mdcopy` command is, but as if Marker were not
        # installed: with a `None` under its name in Python's list of loaded
        # modules, Python's search for the module finds nothing, and any
        # import of it fails. So the test holds in an environment that has it.
        finished = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['marker'] = None; "
                "from mdcopy.cli import main; sys.exit(main())",
                "convert",
                made_up.ALMANAC_CITATION_KEY,
            ],
            cwd=PROJECT_FOLDER,
            env={**os.environ, "MDCOPY_DATA_DIR": str(self.data_folder)},
            capture_output=True,
            timeout=60,
        )

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn(b"The engine is not installed. Nothing was converted.", finished.stderr)
        self.assertNotIn(b"Traceback", finished.stderr)
        self.assertEqual(self.copies(), [])
