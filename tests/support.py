"""What every test of a command needs: the driving seam.

A test runs a command as a user would and judges only two things: what lands in
the library folder, and what the command reports. `CommandTest` sets up a
temporary library folder and tool data folder, starts the stand-in Zotero
service with the made-up library, and offers `mdcopy(...)` to run a command.

Some tests also look at what the stand-ins were asked, because nothing else
shows it: that Zotero receives reading requests only, that the engine is
reached through its seam, and that a file was not sent to the engine a second
time.

The tests of the catalogue and the log look in the tool data folder too, but
only for which files are there and for what a log says. No test reads the
catalogue: what it holds is judged by what `mdcopy status` reports. (One
test makes a catalogue by hand, in an older layout, to see it replaced.)
"""

import copy
import datetime
import io
import json
import shutil
import socket
import sqlite3
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

from mdcopy import cli
from mdcopy.engine import PageResult
from tests.standins import made_up_library as made_up
from tests.standins.clock import StandInClock
from tests.standins.engine import StandInEngine
from tests.standins.terminal import Keyboard, Terminal
from tests.standins.zotero_service import StandInZotero


# The day every test's command believes it is. A made-up date, so that what a
# copy says about when it was made does not depend on when the tests run.
TODAY = datetime.date(2027, 3, 14)


def a_book_of(page_count: int) -> list[PageResult]:
    """A book of so many pages, as the engine returns it, each with a line of text that names it."""
    return [
        PageResult(physical_page=page, body=f"The text of physical page {page}.")
        for page in range(1, page_count + 1)
    ]


@dataclass
class Report:
    """What a command reported: its exit code and everything it printed."""

    exit_code: int
    output: str  # what it printed as its result
    errors: str  # what it printed as a problem

    @property
    def text(self) -> str:
        return self.output + self.errors


def _connect_without_forcing(*args, **kwargs) -> sqlite3.Connection:
    """Open a SQLite file as `sqlite3.connect` does, but let its changes reach the disk in their own time."""
    connection = _sqlite3_connect(*args, **kwargs)
    connection.execute("PRAGMA synchronous = OFF")
    return connection


_sqlite3_connect = sqlite3.connect  # the real one, kept before any test puts another in its place


class CommandTest(unittest.TestCase):
    def setUp(self):
        # The real tool has every change to its catalogue, and every file it
        # writes, forced onto the disk at once, so that a power cut loses
        # nothing. On Windows each forcing takes some thousandths of a second,
        # and over the whole suite they came to more than a minute. No test
        # cuts the power: a test interrupts a run with Ctrl+C or a failure,
        # and what is then in the folder and the catalogue is the same whether
        # or not the disk was made to hurry. So for the tests alone, and with
        # nothing changed in the tool's code, the forcing is left out.
        # `mock.patch` puts one thing in the place of another until `stop` is
        # called; addCleanup calls it when the test is over.
        for patch in (
            mock.patch("sqlite3.connect", _connect_without_forcing),
            mock.patch("os.fsync", lambda file_descriptor: None),
        ):
            patch.start()
            self.addCleanup(patch.stop)

        # addCleanup names something to run when the test is over, whether it
        # passed or failed: here, removing the temporary folder.
        self.temp = Path(tempfile.mkdtemp(prefix="mdcopy-test-"))
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)

        self.library_folder = self.temp / "library folder"
        self.data_folder = self.temp / "tool data"
        self.data_folder.mkdir()

        # The made-up PDFs. The stand-in engine never opens them.
        zotero_storage = self.temp / "zotero storage"
        files = {}
        for attachment_key, filename in made_up.PDF_FILES.items():
            folder = zotero_storage / attachment_key
            folder.mkdir(parents=True)
            files[attachment_key] = folder / filename
            files[attachment_key].write_bytes(b"%PDF-1.4\n% a made-up file for tests\n")
        for attachment_key, filename in made_up.OTHER_FILES.items():
            folder = zotero_storage / attachment_key
            folder.mkdir(parents=True)
            files[attachment_key] = folder / filename
            files[attachment_key].write_bytes(b"a made-up file for tests\n")
        for attachment_key, filename in made_up.MISSING_PDF_FILES.items():
            files[attachment_key] = self.temp / "moved away" / filename  # never made
        self.zotero_files = files

        # The stand-in gets its own copy of the made-up library (deepcopy copies
        # the lists and everything inside them), so a test can change an item
        # the way a user would in Zotero without spoiling the next test.
        self.zotero = StandInZotero(
            copy.deepcopy(made_up.ITEMS), copy.deepcopy(made_up.COLLECTIONS), files
        ).start()
        self.addCleanup(self.zotero.stop)
        # The clock every command reads the time from. It stands still
        # unless the stand-in engine lets time pass on it.
        self.clock = StandInClock()
        # Its own copy of the list of PDFs too, so a test can give the engine
        # other pages for one of them.
        self.engine = StandInEngine(dict(made_up.PAGES_BY_PDF), self.clock)

        self.write_settings(
            library_folder=self.library_folder,
            zotero_address=self.zotero.address,
        )

    # -- arranging ---------------------------------------------------------

    @property
    def settings_file(self) -> Path:
        return self.data_folder / "settings.txt"

    def write_settings(self, **settings) -> None:
        lines = [f"{name} = {value}\n" for name, value in settings.items()]
        self.settings_file.write_text("".join(lines), encoding="utf-8")

    def in_zotero(self, item_key: str) -> dict:
        """The fields of one item in the stand-in Zotero, to change as a user would in Zotero."""
        return next(item["data"] for item in self.zotero.items if item["key"] == item_key)

    def delete_from_zotero(self, item_key: str) -> None:
        """Delete an item for good, with everything that belongs to it, as emptying Zotero's bin does."""
        # `items[:] =` puts new contents into the same list, the one the
        # stand-in service answers from, where `items =` would make another.
        self.zotero.items[:] = [
            item
            for item in self.zotero.items
            if item_key not in (item["key"], item["data"].get("parentItem"))
        ]

    def rewrite_the_header(self, attachment_key: str, header_lines: str) -> None:
        """Put these lines in the place of a copy's header and leave its body as it is.

        This is what another program does to a copy, Obsidian for example,
        when the user edits a property there.
        """
        copy = self.copy_of(attachment_key)
        text = copy.read_text(encoding="utf-8")
        body = text[text.index("\n---\n") + len("\n---\n") :]
        copy.write_text(f"---\n{header_lines}\n---\n{body}", encoding="utf-8", newline="\n")

    def an_address_where_nothing_answers(self) -> str:
        # Asking for port 0 makes the operating system pick a free port. Closing
        # it again at once leaves a port number that nothing is listening on.
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        return f"http://127.0.0.1:{port}"

    # -- acting ------------------------------------------------------------

    def mdcopy(
        self,
        *arguments: str,
        environ: dict | None = None,
        typed: str | None = None,
        stdin: io.TextIOBase | None = None,
        in_a_terminal_window: bool = False,
        yes: bool = True,
    ) -> Report:
        """Run `mdcopy` with these arguments, as a user would type them.

        Left to itself a test's command runs unattended: nobody is at a
        keyboard, what it prints goes to a text, as it does when sent to a
        file, and `convert` is given `--yes`, without which it would stop at
        its question (`yes=False` leaves the option out).

        `typed` puts a user at a terminal window: it is what they type when
        the command asks a question, each answer ending with "\n" for the
        Enter key, and `--yes` is not given; what they type is in what the
        command printed, as it is in the window. `in_a_terminal_window` sends
        what the command prints to the stand-in for a terminal window
        (`tests/standins/terminal.py`) with nobody typing. `stdin` is for
        the rare test that needs the keyboard to do something other than
        type.
        """
        if environ is None:
            environ = {"MDCOPY_DATA_DIR": str(self.data_folder)}
        at_a_keyboard = typed is not None
        if at_a_keyboard or in_a_terminal_window:
            stdout, stderr = Terminal(), Terminal()
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
        if stdin is None:
            stdin = Keyboard(typed, window=stdout) if at_a_keyboard else io.StringIO()
        if yes and not at_a_keyboard and arguments[:1] == ("convert",) and "--yes" not in arguments:
            arguments += ("--yes",)
        exit_code = cli.run(
            list(arguments),
            engine=self.engine,
            environ=environ,
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            today=TODAY,
            clock=self.clock,
        )
        return Report(exit_code, stdout.getvalue(), stderr.getvalue())

    # -- looking at the library folder -------------------------------------

    def copies(self) -> list[Path]:
        """Every copy in the library folder, in the order of their names.

        The folder's own files, whose names begin with an underscore, are not copies.
        """
        if not self.library_folder.exists():
            return []
        return sorted(
            file for file in self.library_folder.glob("*.md") if not file.name.startswith("_")
        )

    @property
    def index_file(self) -> Path:
        return self.library_folder / "_index.jsonl"

    def index(self) -> list[dict]:
        """The lines of the index, each as its named fields."""
        text = self.index_file.read_text(encoding="utf-8")
        return [json.loads(line) for line in text.split("\n") if line]

    def attachments_copied(self) -> set[str]:
        """The attachment keys of the copies in the library folder, from the brackets in their names."""
        return {copy.name.removesuffix("].md").rpartition("[")[2] for copy in self.copies()}

    def copy_of(self, attachment_key: str) -> Path:
        """The one copy whose file name carries this attachment key in brackets."""
        found = [path for path in self.copies() if f"[{attachment_key}]" in path.name]
        self.assertEqual(len(found), 1, f"expected one copy of {attachment_key}, found {found}")
        return found[0]

    def header_and_body(self, copy: Path) -> tuple[dict, str]:
        """Split a copy into its metadata header, as named fields, and its body."""
        text = copy.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"), "the copy does not start with a metadata header")
        header_text, _, body = text[4:].partition("\n---\n")
        # Each line is a name, a colon and a value written as JSON, which is a
        # form YAML reads as it stands. Lines end at a line feed and nowhere else.
        header = {}
        for line in header_text.split("\n"):
            name, _, value = line.partition(": ")
            header[name] = json.loads(value)
        return header, body

    def assert_the_library_folder_holds_only_what_belongs_there(self):
        """Nothing is in the library folder but the copies, the index and the README."""
        belongs = {copy.name for copy in self.copies()} | {"_index.jsonl", "_README.md"}
        there = {entry.name for entry in self.library_folder.iterdir()}
        self.assertEqual(there - belongs, set())

    # -- judging what the command reported ---------------------------------

    def latest_log(self) -> Path:
        """The log of the run of `convert` that started last."""
        logs = (self.data_folder / "logs").glob("*.log")
        return max(logs, key=lambda log: log.stat().st_mtime_ns)

    def final_report(self, report: Report) -> str:
        """What a run of `convert` printed once it was over.

        Its last part: the sentence that counts, what to do next, and where
        the log is. Before it, if any file got no new copy, the part that
        names each such file with its reason.
        """
        parts = report.output.rstrip("\n").split("\n\n")
        self.assertRegex(parts[-1], r"^(Stopped: )?[0-9][0-9,]* [a-z]")
        not_converted = ("Failed", "Skipped", "Cannot be converted", "Hand-edited")
        if len(parts) > 1 and parts[-2].startswith(not_converted):
            return parts[-2] + "\n\n" + parts[-1] + "\n"
        return parts[-1] + "\n"

    def assert_stopped_with_a_plain_message(self, report: Report, *parts_of_the_message: str):
        """The command did not succeed, said why in plain words, and wrote no copy."""
        self.assertNotEqual(report.exit_code, 0)
        for part in parts_of_the_message:
            self.assertIn(part, report.errors)
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(self.copies(), [])

    def batches_asked_for(self) -> list[tuple[int, int]]:
        """The first and last physical page of each request the engine had, in order."""
        return [(asked.physical_pages[0], asked.physical_pages[-1]) for asked in self.engine.asked]

    def assert_zotero_was_not_asked(self):
        self.assertEqual(self.zotero.requests, [])
