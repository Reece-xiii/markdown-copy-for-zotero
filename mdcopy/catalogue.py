"""The catalogue: the tool's own record of where things stand.

It is one SQLite file in the tool data folder, never in the library folder,
which may sit in a cloud-synced folder. SQLite is a small database kept in a
single file; Python can read and write it with nothing added.

The catalogue holds two lists:

- **The copies** it has seen in the library folder, each by its file name: a
  quick note of what reading the copy gave, so that a command need not read
  every copy again. It can be made again from the folder at any time.
- **The attachments that have no copy**, each by its attachment key: the ones
  a run chose and has not converted, and the ones that failed, with the
  reason. Nothing else knows these, so they are what a lost catalogue loses.

An attachment is "converted" when its copy is in the first list; it is then
never in the second. That is why only three of the four conversion states are
written down here.

It also keeps the finished page batches of a PDF whose copy is not written
yet, so that the next attempt at it goes on from where the last one stopped
(see `page_batches.py`). A lost catalogue loses them, and the file is then
read again from its first page.

The catalogue also remembers which library folder its notes are about, and
what `mdcopy refresh` found when it last read Zotero: the day, and how many
attachments in Zotero had no copy.

Every change is saved the moment it is made, so an interrupted run loses none.
"""

import datetime
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from mdcopy.problems import Problem
from mdcopy.wording import to

CATALOGUE_FILE_NAME = "catalogue.sqlite"

# The number of this layout of the catalogue. Raise it whenever a list gains
# or loses a column. A catalogue with another number, written by an older or
# a newer version of the tool, is emptied and filled again from the library
# folder; what that loses is the list of failed and skipped files, and the
# finished page batches of files whose copy is not written yet. (The first layout, of
# the version before copies were adopted, wrote no number, which reads as 0.)
LAYOUT = 5

# The conversion states of an attachment that has no copy. A file is skipped
# when the engine made no progress on it for 15 minutes (or as many as the
# settings say).
NOT_CONVERTED = "not converted"
FAILED = "failed"
SKIPPED = "skipped"
# `Literal` says that a value of this kind is one of exactly these three texts.
State = Literal["not converted", "failed", "skipped"]


@dataclass(frozen=True)
class Entry:
    """Where an attachment that has no copy stands."""

    attachment_key: str
    label: str  # what to call it when reporting: its copy's name without ".md"
    state: State
    reason: str = ""  # why it failed, or why it is not converted; may be empty
    # Whether a failure is tried again only when the user asks. True when the
    # engine was set to work on the file and failed. False when the tool saw
    # before starting that it could not convert the file, for example because
    # the file was not there: looking again costs nothing, so every run does.
    retry_on_request: bool = False


@dataclass(frozen=True)
class ReadingOfZotero:
    """What `mdcopy refresh` found when it last read Zotero."""

    on: datetime.date
    without_a_copy: int  # how many attachments in Zotero had no copy in the library folder


@dataclass(frozen=True)
class KnownCopy:
    """What the catalogue has noted of one copy in the library folder."""

    file_name: str
    attachment_key: str  # the key in brackets in its name
    # The file's size and the moment it was last written, as the operating
    # system gives them. While both are as noted, the file has not changed
    # and need not be read again.
    size: int
    last_written: int
    header_read: bool  # whether its metadata header could be read
    hand_edited: str  # why it is treated as hand-edited; empty if it is not
    # Whether its line in the index was put right when it was last read.
    # `status` reads copies but leaves the index alone, and notes False.
    in_the_index: bool
    # The flags its header carries, as `refresh` last wrote them: "stale",
    # "orphaned" and the rest. Empty if the header cannot be read.
    flags: tuple[str, ...] = ()
    # Whether its header carries a warning of runaway repetition.
    runaway_repetition: bool = False

    @property
    def label(self) -> str:
        """What to call it when reporting: its name without ".md"."""
        return self.file_name.removesuffix(".md")


def catalogue_file(data_folder: Path) -> Path:
    return data_folder / CATALOGUE_FILE_NAME


class Catalogue:
    def __init__(self, data_folder: Path):
        self.file = catalogue_file(data_folder)
        # `sqlite3.Error` is everything SQLite can complain of. `from None`
        # tells Python not to attach its own error to the Problem; the plain
        # message is all the user should see.
        try:
            data_folder.mkdir(parents=True, exist_ok=True)
            # isolation_level=None: each change is saved as soon as it is made.
            self._database = sqlite3.connect(self.file, isolation_level=None)
        except (OSError, sqlite3.Error):
            raise _unreadable(self.file) from None
        try:
            self._make_the_lists()
        except sqlite3.Error:
            self.close()
            raise _unreadable(self.file) from None

    def _make_the_lists(self) -> None:
        # SQLite keeps one number in the file for the program's own use
        # ("user_version"). The tool keeps the number of its layout there.
        # SQLite answers with a row of one value; `(layout,) =` takes it out.
        (layout,) = self._database.execute("PRAGMA user_version").fetchone()
        if layout == LAYOUT:
            return  # the lists are there, made by this version of the tool
        for name in ("attachments", "copies", "about", "reading_of_zotero", "page_batches"):
            self._database.execute(f"DROP TABLE IF EXISTS {name}")
        self._database.execute(
            "CREATE TABLE attachments ("
            " attachment_key TEXT PRIMARY KEY,"
            " label TEXT NOT NULL,"
            " state TEXT NOT NULL,"
            " reason TEXT NOT NULL,"
            " retry_on_request INTEGER NOT NULL)"
        )
        self._database.execute(
            "CREATE TABLE copies ("
            " file_name TEXT PRIMARY KEY,"
            " attachment_key TEXT NOT NULL,"
            " size INTEGER NOT NULL,"
            " last_written INTEGER NOT NULL,"
            " header_read INTEGER NOT NULL,"
            " hand_edited TEXT NOT NULL,"
            " in_the_index INTEGER NOT NULL,"
            " flags TEXT NOT NULL,"  # a list, written as JSON
            " runaway_repetition INTEGER NOT NULL)"
        )
        # One line: the library folder the notes of copies are about.
        self._database.execute("CREATE TABLE about (library_folder TEXT NOT NULL)")
        # One line, or none before the first `refresh`.
        self._database.execute(
            "CREATE TABLE reading_of_zotero (day TEXT NOT NULL, without_a_copy INTEGER NOT NULL)"
        )
        # The finished page batches of a PDF whose copy is not written yet.
        # `made_from` says what they were made from; `pages` holds the
        # engine's page results, as JSON.
        self._database.execute(
            "CREATE TABLE page_batches ("
            " attachment_key TEXT NOT NULL,"
            " made_from TEXT NOT NULL,"
            " first_page INTEGER NOT NULL,"
            " pages TEXT NOT NULL,"
            " PRIMARY KEY (attachment_key, first_page))"
        )
        self._database.execute(f"PRAGMA user_version = {LAYOUT}")

    def close(self) -> None:
        """Let go of the file. Until then Windows will not let it be moved or deleted."""
        self._database.close()

    # -- which library folder -------------------------------------------------

    def turn_to(self, library_folder: Path) -> None:
        """Say which library folder the tool is working with.

        If the notes of copies are about another folder, because the setting
        was changed, they are dropped: this folder is one the catalogue has
        never seen, and what is in it will be adopted. What the last
        reading of Zotero found goes with them: it was a count of the copies
        that folder lacked. The attachments that failed stay on record; a
        failure is about the source file, not about the folder.
        """
        folder = _storable(str(library_folder))
        if self._read("SELECT library_folder FROM about") != [(folder,)]:
            self._write_together(
                ("DELETE FROM copies", ()),
                ("DELETE FROM reading_of_zotero", ()),
                ("DELETE FROM about", ()),
                ("INSERT INTO about (library_folder) VALUES (?)", (folder,)),
            )

    # -- the last reading of Zotero -------------------------------------------

    def note_reading_of_zotero(self, reading: ReadingOfZotero) -> None:
        """Note what `refresh` found in Zotero, in place of what it found the time before."""
        self._write_together(
            ("DELETE FROM reading_of_zotero", ()),
            (
                "INSERT INTO reading_of_zotero (day, without_a_copy) VALUES (?, ?)",
                (reading.on.isoformat(), reading.without_a_copy),
            ),
        )

    def last_reading_of_zotero(self) -> ReadingOfZotero | None:
        """What `refresh` found when it last read Zotero. None if it never has."""
        rows = self._read("SELECT day, without_a_copy FROM reading_of_zotero")
        if not rows:
            return None
        day, without_a_copy = rows[0]
        return ReadingOfZotero(datetime.date.fromisoformat(day), without_a_copy)

    # -- the attachments that have no copy ------------------------------------

    def entries(self) -> dict[str, Entry]:
        """Every attachment that has no copy, by its key, in the order of their labels."""
        rows = self._read(
            "SELECT attachment_key, label, state, reason, retry_on_request"
            " FROM attachments ORDER BY label, attachment_key"
        )
        return {
            key: Entry(key, label, state, reason, bool(retry_on_request))
            for key, label, state, reason, retry_on_request in rows
        }

    def record(self, entry: Entry) -> None:
        """Write down where an attachment that has no copy stands, in place of what was known."""
        self._write_together(
            (
                "INSERT OR REPLACE INTO attachments"
                " (attachment_key, label, state, reason, retry_on_request)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    entry.attachment_key,
                    _storable(entry.label),
                    entry.state,
                    _storable(entry.reason),
                    int(entry.retry_on_request),
                ),
            )
        )

    # -- the copies -----------------------------------------------------------

    def copies(self) -> dict[str, KnownCopy]:
        """Every copy noted, by its file name, in the order of the names."""
        rows = self._read(
            "SELECT file_name, attachment_key, size, last_written, header_read, hand_edited,"
            " in_the_index, flags, runaway_repetition FROM copies ORDER BY file_name"
        )
        return {
            row[0]: KnownCopy(
                row[0],
                row[1],
                row[2],
                row[3],
                bool(row[4]),
                row[5],
                bool(row[6]),
                tuple(json.loads(row[7])),
                bool(row[8]),
            )
            for row in rows
        }

    def note_copy(self, copy: KnownCopy) -> None:
        """Note what reading a copy gave, in place of what was noted of it before.

        The attachment whose copy this is has a copy now, so it leaves the
        list of those that have none.
        """
        self._write_together(
            (
                "INSERT OR REPLACE INTO copies"
                " (file_name, attachment_key, size, last_written, header_read, hand_edited,"
                " in_the_index, flags, runaway_repetition) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    copy.file_name,
                    copy.attachment_key,
                    copy.size,
                    copy.last_written,
                    int(copy.header_read),
                    copy.hand_edited,
                    int(copy.in_the_index),
                    json.dumps(copy.flags),
                    int(copy.runaway_repetition),
                ),
            ),
            ("DELETE FROM attachments WHERE attachment_key = ?", (copy.attachment_key,)),
        )

    def forget_copy(self, file_name: str) -> None:
        """Drop what was noted of a copy that is no longer in the library folder."""
        self._write_together(("DELETE FROM copies WHERE file_name = ?", (file_name,)))

    # -- the finished page batches -------------------------------------------

    def kept_batches(self, attachment_key: str, made_from: str) -> dict[int, str]:
        """The finished page batches of an attachment that were made from this, each by its first page."""
        rows = self._read_with(
            "SELECT first_page, pages FROM page_batches"
            " WHERE attachment_key = ? AND made_from = ? ORDER BY first_page",
            (attachment_key, made_from),
        )
        return dict(rows)

    def keep_batch(self, attachment_key: str, made_from: str, first_page: int, pages: str) -> None:
        """Keep a finished page batch. Batches of the attachment made from anything else go."""
        self._write_together(
            (
                "DELETE FROM page_batches WHERE attachment_key = ? AND made_from != ?",
                (attachment_key, made_from),
            ),
            (
                "INSERT OR REPLACE INTO page_batches (attachment_key, made_from, first_page, pages)"
                " VALUES (?, ?, ?, ?)",
                (attachment_key, made_from, first_page, pages),
            ),
        )

    def drop_batches(self, attachment_key: str) -> None:
        """Let go of every kept page batch of an attachment."""
        self._write_together(
            ("DELETE FROM page_batches WHERE attachment_key = ?", (attachment_key,))
        )

    # -- asking SQLite --------------------------------------------------------

    def _read(self, question: str) -> list[tuple]:
        return self._read_with(question, ())

    def _read_with(self, question: str, values: tuple) -> list[tuple]:
        """Ask SQLite a question whose question marks it fills in from the values."""
        try:
            return self._database.execute(question, values).fetchall()
        except sqlite3.Error:
            raise _unreadable(self.file) from None

    def _write_together(self, *commands: tuple[str, tuple]) -> None:
        """Carry out these commands, each with its values, as one change: all of them or none.

        The question marks in a command are filled in by SQLite from the
        values, so no text from Zotero is ever read as part of the command.
        """
        try:
            # Between BEGIN and COMMIT SQLite saves nothing; at COMMIT it
            # saves everything at once. A run that is killed in between
            # leaves the catalogue as it was before BEGIN.
            self._database.execute("BEGIN")
            for command, values in commands:
                self._database.execute(command, values)
            self._database.execute("COMMIT")
        except sqlite3.Error as error:
            # ROLLBACK gives up what was begun, if anything was.
            if self._database.in_transaction:
                self._database.execute("ROLLBACK")
            raise Problem(
                "The tool cannot write to its catalogue, where it keeps track of its work.\n"
                f"  {self.file}\n"
                f"  {error}\n"
                "  The Markdown copies made so far stay as they are."
            ) from None


def _storable(text: str) -> str:
    """The text in a form SQLite accepts.

    SQLite refuses half of a character that has lost its other half, which
    text from the web or an error message can hold. "backslashreplace" writes
    such a half as its number, for example \\ud83d, and leaves the rest alone.
    """
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


def _unreadable(file: Path) -> Problem:
    return Problem(
        "The tool cannot read its catalogue, where it keeps track of its work.\n"
        f"  {file}\n"
        f"  {to('put it right', 'move that file away or delete it, then run the command again')}\n"
        "  The Markdown copies stay as they are and are not converted again;\n"
        "  only the list of failed files is lost."
    )
