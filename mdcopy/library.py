"""The library folder writer: how a copy is named, laid out, written and read back.

Which fields a header holds, which of them are the tool's own, and which
flags a copy can carry are said here. When a header is rewritten, and what
it should then say, is `in_step.py`'s business.
"""

import datetime
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from mdcopy import __version__, front_matter, runaway_loops
# Under another name, because `pictures` is already the name of a copy's pictures in this file.
from mdcopy import pictures as the_pictures
from mdcopy.engine import (
    BALANCED_MODE,
    BALANCED_MODE_EXPLAINED,
    FROM_IMAGE,
    FROM_PDF_TEXT,
    EngineDescription,
    ReadFrom,
    ReadingSettings,
)
from mdcopy.settings import ALL, OFF, ON
from mdcopy.zotero import Attachment

# The folder's own files. Their names begin with an underscore, which no copy's does.
INDEX_FILE_NAME = "_index.jsonl"
README_FILE_NAME = "_README.md"
# What a file is called while it is being written (see `_write_whole`). The
# name begins with an underscore and does not end in ".md", so it is never
# taken for a copy, and one file is written at a time, so one name is enough.
UNFINISHED_FILE_NAME = "_unfinished.tmp"

# The README's text is kept beside this file, as Markdown, so that it can be
# read and reworded without touching the code. `__file__` is this file.
README_SOURCE = Path(__file__).with_name("folder_readme.md")

# A file name, ".md" included, is never longer than this.
LONGEST_FILE_NAME = 120
# The author's part of a file name is never longer than this.
LONGEST_AUTHOR = 50

# The characters Windows does not allow in a file name. (A colon is the
# dangerous one: Windows would not refuse it, it would quietly write somewhere
# else.) \x00-\x1f is the invisible control characters. The last part,
# \ud800-\udfff, is halves of characters that have lost their other half:
# Windows would take one in a file name, but it cannot be written into the
# index, the log or the catalogue, and a sync program may refuse it.
FORBIDDEN_IN_A_FILE_NAME = '[<>:"/\\\\|?*\x00-\x1f\ud800-\udfff]'

# Characters that may not stand in the header or the index as themselves. Some
# programs take three of them for the end of a line ("next line", "line
# separator", "paragraph separator"); a strict YAML reader refuses a header
# that holds any of the others, which are invisible control characters and
# halves of characters that have lost their other half. Text saved from the
# web or copied out of a PDF can carry any of them.
NOT_AS_THEMSELVES = re.compile("[\x7f-\x9f\u2028\u2029\ud800-\udfff\ufffe\uffff]")


@dataclass(frozen=True)
class PrintedPage:
    """The printed page number a page is to be marked with."""

    number: str  # as it is written in the marker: "170", "xi"
    inferred: bool = False  # whether it was worked out from other pages, not read on this one


@dataclass(frozen=True)
class Page:
    """One page of a copy, as a conversion channel hands it to the writer."""

    # Its position in the PDF, counted from 1. None in a copy of an EPUB,
    # which has no physical pages: there a page is the stretch of text from
    # one printed page marker to the next.
    physical_page: int | None
    body: str  # its text as Markdown, with no page marker in it
    printed_page: PrintedPage | None = None  # the printed page number to mark it with, if any
    # How the engine read its words, by its own record of the page: from the
    # page's picture or from the PDF's own text. None in a copy of an EPUB.
    read_from: ReadFrom | None = None


@dataclass(frozen=True)
class Converted:
    """What a conversion channel hands the writer: the copy's pages, in order, its warnings and its pictures.

    A warning is what the conversion found that a reader of the copy should
    know before quoting it, in one sentence. `pictures` are the pictures that
    were kept, by their file names in the copy's subfolder
    (`pictures_folder_of`), which the pages link to.
    """

    pages: list[Page]
    warnings: list[str]
    # `default_factory` gives each record an empty set of its own.
    pictures: dict[str, bytes] = field(default_factory=dict)


def write_copy(
    library_folder: Path,
    attachment: Attachment,
    converted: Converted,
    *,
    made_by: EngineDescription | None,
    read_with: ReadingSettings,
    page_batch_size: int,
    converted_on: datetime.date,
    over_a_hand_edited_copy: bool = False,
) -> Path:
    """Write the copy of one attachment into the library folder and return its file.

    `made_by`, `read_with` and `page_batch_size` say how it was made, which
    its header records. `made_by` is None for a copy the tool made without
    an engine: an EPUB's.

    If the attachment has a copy already, the new one takes its place and
    its name. A copy the user has edited by hand is never written over,
    unless `over_a_hand_edited_copy` says so: `HandEdited` is raised instead.
    """
    library_folder.mkdir(parents=True, exist_ok=True)
    file = library_folder / names_of_the_copies(library_folder, [attachment])[0]
    body = body_of(converted.pages)
    fields = header_fields(
        attachment, converted, body, made_by, read_with, page_batch_size, converted_on
    )
    if file.is_file():
        # The copy is being made again. It is looked at here, at the last
        # moment before it is written over: the user may have edited it
        # while the engine was at work on its pages.
        there = read_copy(file)
        if there.hand_edited and not over_a_hand_edited_copy:
            raise HandEdited(there.hand_edited)
        # The tool's own fields are written afresh; a field the user added
        # to the header is kept, after them.
        fields = with_what_the_user_added(fields, there.fields or {})
    text = metadata_header(fields) + "\n" + body
    # The pictures first, then the copy that links to them, then its line in
    # the index: a run that is interrupted between them leaves a picture no
    # copy links to, or a copy with no line, never a link or a line to nothing.
    subfolder = library_folder / pictures_folder_of(file.name)
    _keep_the_pictures(subfolder, converted.pictures)
    _write_whole(file, text)
    # Pictures of an earlier making of the copy, which it no longer links to.
    _clear_away_pictures_not_in(subfolder, converted.pictures)
    index = Index(library_folder)
    index.put(file.name, fields)
    index.write()
    put_the_readme_in_place(library_folder)
    return file


class HandEdited(Exception):
    """Raised when a copy is not written over because the user has edited it by hand.

    Its message is the reason the copy counts as hand-edited.
    """


def rewrite_header(copy: Path, fields: dict, read: "CopyRead") -> None:
    """Give a copy a new metadata header, and leave everything below it as it was read.

    The header is written in the tool's own layout. The rest of the file
    goes back character for character, whatever the user has made of it.
    """
    _write_whole(copy, metadata_header(fields) + read.body)


# -- safe writing --------------------------------------------------------------


def _keep_the_pictures(subfolder: Path, pictures: dict[str, bytes]) -> None:
    """Save the copy's pictures in its subfolder, each whole or not at all."""
    if pictures:
        subfolder.mkdir(exist_ok=True)
    for name, image in pictures.items():
        _write_whole(subfolder / name, image)


def _clear_away_pictures_not_in(subfolder: Path, pictures: dict[str, bytes]) -> None:
    """Remove the copy's earlier pictures that it no longer has, and the subfolder if it is then empty.

    Only a file with a name the tool gives a picture is removed. Anything
    else in the subfolder was put there by somebody else, and stays (spec
    SQ-35: the tool owns what it writes, and keeps what the user adds).
    """
    if not subfolder.is_dir():
        return
    for file in subfolder.iterdir():
        if file.is_file() and the_pictures.is_the_tools(file.name) and file.name not in pictures:
            file.unlink()
    if not any(subfolder.iterdir()):
        subfolder.rmdir()


def _write_whole(file: Path, text: str | bytes) -> None:
    """Write a file so that it is there whole or not at all.

    The text goes into a file with a name of its own first. Only when all of
    it is safely on the disk does that file take the real name, which the
    operating system does in one step: `os.replace` puts it in the place of
    whatever had the name before. A run that is interrupted, or a computer
    that is switched off, while the text is being written leaves the real
    file as it was.
    """
    unfinished = file.with_name(UNFINISHED_FILE_NAME)
    try:
        # Bytes, such as a picture's, are written as they are ("wb").
        if isinstance(text, bytes):
            opened = unfinished.open("wb")
        else:
            opened = unfinished.open("w", encoding="utf-8", newline="\n")
        with opened as writing:
            writing.write(text)
            # Python and Windows each keep what is written in memory for a
            # while. These two lines have it put on the disk now.
            writing.flush()
            os.fsync(writing.fileno())
        os.replace(unfinished, file)
    # BaseException is everything that can stop the writing, Ctrl+C included.
    # `raise` alone passes it on once the unfinished file has been removed.
    except BaseException:
        unfinished.unlink(missing_ok=True)
        raise


def clear_away_unfinished(library_folder: Path) -> None:
    """Remove what a run that was killed while writing left in the folder, if anything."""
    (library_folder / UNFINISHED_FILE_NAME).unlink(missing_ok=True)


# -- file names ----------------------------------------------------------------


def names_of_the_copies(library_folder: Path, attachments: Sequence[Attachment]) -> list[str]:
    """The file name of each attachment's copy: the one it has, or the one it will be given.

    A copy that is already there keeps the name it was first given, whatever
    has changed in Zotero since. The folder is looked through once for all
    of them, not once for each.
    """
    # by attachment key; of two files with the same key, the first by name
    already_there: dict[str, str] = {}
    if library_folder.is_dir():
        for file in copies_in(library_folder):
            already_there.setdefault(key_in_the_name(file.name), file.name)
    return [
        already_there.get(attachment.key) or new_file_name(attachment) for attachment in attachments
    ]


def new_file_name(attachment: Attachment) -> str:
    """The name for a copy that has none yet: `Author - Year - Title [ATTACHMENTKEY].md`.

    The key in brackets is what the tool goes by. It is never shortened; a name
    that would be too long loses the end of its title instead.

    A parentless attachment needs no rule of its own here. The work it is given
    holds only the attachment's own title, so the name takes that title, and
    "Unknown" as author because there is none.
    """
    item = attachment.item
    families = [_fit_for_a_file_name(author.family) for author in item.authors]
    families = [family for family in families if family]
    if not families:
        author = "Unknown"
    elif len(families) == 1:
        author = families[0]
    elif len(families) == 2:
        author = f"{families[0]} and {families[1]}"
    else:
        author = f"{families[0]} et al."
    # An author can be an institution with a very long name. It is held to a
    # length that always leaves the title room.
    author = _shortened(author, LONGEST_AUTHOR)
    # `:04d` writes the year with four digits: the year 800 as "0800".
    year = f"{item.year:04d}" if item.year is not None else "n.d."
    # Zotero's short title if there is one, otherwise the title up to its first colon.
    title = _fit_for_a_file_name(item.short_title) or _fit_for_a_file_name(
        item.title.partition(":")[0]
    )

    name = f"{author} - {year}"
    ending = _ending_of_the_name(attachment)
    if title:
        room = LONGEST_FILE_NAME - len(name) - len(" - ") - len(ending)
        name += " - " + _shortened(title, room)
    return name + ending


def _ending_of_the_name(attachment: Attachment) -> str:
    """How the name of this attachment's copy ends: the key in brackets. A copy is known by it."""
    return f" [{attachment.key}].md"


def _fit_for_a_file_name(text: str) -> str:
    """Forbidden characters become spaces, runs of spaces close up, trailing dots and spaces go."""
    text = re.sub(FORBIDDEN_IN_A_FILE_NAME, " ", text)
    return re.sub(r"\s+", " ", text).strip(" .")


def _shortened(text: str, longest: int) -> str:
    """The text, cut to at most `longest` characters, at the end of a whole word if it can be."""
    if len(text) <= longest:
        return text
    cut = text[:longest]
    # If the cut fell inside a word, go back to the space before it. But not
    # when that would throw away more than half: a title in Chinese has no
    # spaces at all, and is simply cut where the room ends.
    if text[longest] != " " and " " in cut[longest // 2 :]:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" .,;-")


def pictures_folder_of(copy_name: str) -> str:
    """The name of the subfolder where a copy's kept pictures are: the copy's own name, without ".md"."""
    return copy_name.removesuffix(".md")


def key_in_the_name(file_name: str) -> str:
    """The attachment key at the end of a copy's file name. Empty if the name is not a copy's.

    A copy is known by how its name ends: a space, Zotero's key for the
    attachment in square brackets, and ".md". A key of Zotero's is eight
    capital letters and digits. This is the one place that says so; any other
    Markdown file in the folder, a note of the user's for example, is not a
    copy, and the tool neither reads nor lists it.
    """
    found = re.search(r" \[([A-Z0-9]{8})\]\.md$", file_name)
    return found.group(1) if found else ""


def copies_in(library_folder: Path) -> list[Path]:
    """Every copy in the folder, in the order of the file names: the files named as copies."""
    return sorted(
        file
        for file in library_folder.iterdir()
        if key_in_the_name(file.name) and _can_be_written_down(file.name) and file.is_file()
    )


def _can_be_written_down(file_name: str) -> bool:
    """Whether the name is text that a file can hold.

    Windows allows a file name with half of a character that has lost its
    other half. Neither the index nor the catalogue can hold such a name, so a
    file with one is not taken for a copy. The tool never gives a copy such a
    name.
    """
    try:
        file_name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


# -- the body ------------------------------------------------------------------


def body_of(pages: Sequence[Page]) -> str:
    """The body: each page's text, preceded by its markers, each on a line of its own.

    `{12}` marks physical page 12, counted from 1 as a PDF viewer counts. A page
    with no text still gets its marker. `<!-- Page: 170 -->` is the printed
    page number, for a page that has one that can be trusted; `(inferred)`
    after the number says that it was not read on the page.
    """
    blocks = []
    for page in pages:
        if page.physical_page is not None:
            blocks.append("{" + str(page.physical_page) + "}")
        if page.printed_page is not None:
            inferred = " (inferred)" if page.printed_page.inferred else ""
            blocks.append(f"<!-- Page: {page.printed_page.number}{inferred} -->")
        if page.body.strip():
            # Only empty lines around the page's text are dropped. Spaces at the
            # start of its first line stay: in Markdown they can mean something.
            blocks.append(page.body.strip("\n"))
    return "\n\n".join(blocks) + "\n"


# -- the metadata header -------------------------------------------------------


# The fields of a header that are the tool's own, in the order they are
# written: this is the one place that says which they are. Any other field
# in a header is one the user added, which the tool keeps, after its own
# (spec SQ-35). `header_fields` says what each holds for a new copy, and
# refuses to go on if the two disagree; a ticket that adds a field adds it
# to both.
THE_TOOLS_FIELDS = (
    # From Zotero: `fields_from_zotero` gives these.
    "title",
    "authors",
    "year",
    "item_type",
    "publication",
    "doi",
    "isbn",
    "citation_key",
    "zotero_item_key",
    "zotero_attachment_key",
    "zotero_link",
    "collections",
    "zotero_tags",
    "abstract",
    # About the conversion.
    "source_file",
    "source_format",
    "converter_tool",
    "converter_engine",
    "reading_mode",
    "mathematics_reading",
    "keep_pictures",
    "page_batch_size",
    "low_video_memory",
    "margin_sides",
    "margin_top",
    "margin_bottom",
    "converted_on",
    "page_count",
    "pages_read_from_image",
    "pages_read_from_pdf_text",
    "printed_pages_read",
    "printed_pages_inferred",
    "printed_pages_none",
    "flags",
    "warnings",
    # The copy's own record.
    "zotero_version",
    "source_fingerprint",
    "body_fingerprint",
)

# The fields of a header whose value is a list. A ticket that adds such a
# field to `header_fields` adds its name here.
FIELDS_THAT_ARE_LISTS = ("authors", "collections", "zotero_tags", "flags", "warnings")

# The flags a copy can carry, spelt as the folder's README spells them and in
# the order they are written.
STALE = "stale"
ORPHANED = "orphaned"
HAND_EDITED = "hand-edited"
PARENTLESS = "parentless"
FILE_MISSING = "file missing"
FLAGS = (STALE, ORPHANED, HAND_EDITED, PARENTLESS, FILE_MISSING)


def _reading_mode_as_written(reading_mode: str) -> str:
    """The reading mode as a copy's header writes it: Balanced mode carries its line wherever it is shown."""
    if reading_mode == BALANCED_MODE:
        return f"{BALANCED_MODE}. {BALANCED_MODE_EXPLAINED}"
    return reading_mode


def fields_from_zotero(attachment: Attachment) -> dict:
    """The fields of a header that say what Zotero says of the work, in the order they are written.

    These are the fields `refresh` rewrites when Zotero says something else.
    A field Zotero has nothing for is written as nothing (`null`), or as an
    empty list.
    """
    item = attachment.item
    return {
        "title": item.title or None,
        "authors": [
            f"{author.family}, {author.given}" if author.given else author.family
            for author in item.authors
        ],
        "year": item.year,
        "item_type": item.item_type or None,
        "publication": item.publication or None,
        "doi": item.doi or None,
        "isbn": item.isbn or None,
        "citation_key": item.citation_key or None,
        # A parentless attachment has no item, so no item key; its link
        # opens the attachment.
        "zotero_item_key": item.key or None,
        "zotero_attachment_key": attachment.key,
        "zotero_link": item.link,
        "collections": list(item.collections),
        # Not "tags": Obsidian takes a field of that name for its own tags.
        "zotero_tags": list(item.tags),
        "abstract": item.abstract or None,
    }


def header_fields(
    attachment: Attachment,
    converted: Converted,
    body: str,
    made_by: EngineDescription | None,
    read_with: ReadingSettings,
    page_batch_size: int,
    converted_on: datetime.date,
) -> dict:
    """The fields of a copy's metadata header, in the order they are written.

    `body` is the copy's body as it will be written, made from the pages.

    The same fields, under the same names, make the copy's line in the index.

    A value is a text, a number or a list of texts, and never a set of named
    values: the folder must work in Obsidian, whose properties panel cannot
    show those. For the same reason no field is called `tags`, `aliases` or
    `cssclasses`, which Obsidian keeps for itself.
    """
    pages = converted.pages
    epub = attachment.format == "epub"
    # The two stars put the fields of one set of named values into another.
    fields = {
        **fields_from_zotero(attachment),
        # About the conversion. The file's name only: where it is on this
        # computer is nobody else's business, and the folder may be shared.
        "source_file": attachment.file.name if attachment.file else None,
        "source_format": attachment.format,
        "converter_tool": f"mdcopy {__version__}",
        "converter_engine": f"{made_by.name} {made_by.version}" if made_by else None,
        # The settings in force when it was made, each a plain field: words,
        # not true and false, which Obsidian would show as tick boxes. An
        # EPUB is read by the tool itself, with no engine, so of the
        # settings only keep pictures applies to it; the others are `null`.
        "reading_mode": None if epub else _reading_mode_as_written(read_with.reading_mode),
        "mathematics_reading": None if epub else ON if read_with.mathematics_reading else OFF,
        "keep_pictures": ALL if read_with.keep_pictures else OFF,
        "page_batch_size": None if epub else page_batch_size,
        "low_video_memory": None if epub else ON if read_with.low_video_memory else OFF,
        # The margins, in percent of the page: text lying wholly inside one
        # was left out of the body. An EPUB has no pages, so no margins.
        "margin_sides": None if epub else read_with.margin_sides,
        "margin_top": None if epub else read_with.margin_top,
        "margin_bottom": None if epub else read_with.margin_bottom,
        "converted_on": converted_on.isoformat(),
        # An EPUB has no physical pages, so there are none to count, and no
        # count of those without a printed page number.
        "page_count": None if epub else len(pages),
        # How many pages the engine read from their picture, and how many from
        # the PDF's own text, by its own record of each page.
        "pages_read_from_image": None if epub else sum(page.read_from == FROM_IMAGE for page in pages),
        "pages_read_from_pdf_text": None
        if epub
        else sum(page.read_from == FROM_PDF_TEXT for page in pages),
        # How many pages have a printed page number that was read, one that
        # was inferred, or none. `sum` counts the pages for which the test
        # after it holds.
        "printed_pages_read": sum(
            page.printed_page is not None and not page.printed_page.inferred for page in pages
        ),
        "printed_pages_inferred": sum(
            page.printed_page is not None and page.printed_page.inferred for page in pages
        ),
        "printed_pages_none": None if epub else sum(page.printed_page is None for page in pages),
        # A copy that has just been made is in step with Zotero and nobody
        # has edited it, so this is the one flag it can carry. The others
        # are `refresh`'s to write (see `in_step.py`).
        "flags": [PARENTLESS] if attachment.parentless else [],
        "warnings": list(converted.warnings),
        # The copy's own record. By the two fingerprints a change to the copy
        # or to its source is noticed by a tool that has never seen the copy:
        # on a new computer, or after the catalogue was lost. The version
        # number is for information only. It is the number of one Zotero
        # installation and means nothing to another, so nothing in the tool
        # goes by it (spec SQ-34).
        "zotero_version": attachment.item.version,
        "source_fingerprint": fingerprint_of_the_source(attachment),
        "body_fingerprint": fingerprint_of_a_body(body),
    }
    # `THE_TOOLS_FIELDS` is what the rest of the tool goes by. A field that
    # is in one and not in the other would be written by `convert` and then
    # taken for the user's own by `refresh`, so that is found out here, at
    # the first copy written, and not in somebody's library.
    if tuple(fields) != THE_TOOLS_FIELDS:
        raise RuntimeError("header_fields and THE_TOOLS_FIELDS name different fields")
    return fields


# -- fingerprints --------------------------------------------------------------
#
# A fingerprint is a short code worked out from some contents, which changes
# when the contents change. Both kinds here are MD5 checksums, the kind Zotero
# itself keeps of a stored file, written as "md5:" and 32 letters and digits.


def fingerprint_of_the_source(attachment: Attachment) -> str | None:
    """The fingerprint of the file the attachment now has in Zotero. None if it cannot be told.

    It is the checksum Zotero keeps of the file. Where Zotero keeps none, as
    for a linked file, the tool works out the same checksum from the file;
    if the file is not there to be read, there is no telling.
    """
    if attachment.checksum:
        return f"md5:{attachment.checksum}"
    if attachment.file is None:
        return None
    checksum = hashlib.md5()
    # "rb" reads the file as it is, byte for byte. It is taken in pieces of a
    # million bytes, so that a large PDF is never in memory whole. `:=` gives
    # the piece its name and tests it in one go: the loop ends at the first
    # empty piece, which is the end of the file.
    try:
        with attachment.file.open("rb") as file:
            while piece := file.read(1_000_000):
                checksum.update(piece)
    except OSError:
        return None
    return f"md5:{checksum.hexdigest()}"


def fingerprint_of_a_body(body: str) -> str:
    """The fingerprint of a copy's body: of everything below its metadata header.

    Empty lines at the very start and end do not count, and neither does the
    way the ends of lines are written (Windows programs write them
    differently from others). A program that rewrites the header, or a sync
    that changes line ends, then does not make a body look edited by hand.
    """
    as_written = body.replace("\r\n", "\n").strip("\n")
    return f"md5:{hashlib.md5(as_written.encode('utf-8')).hexdigest()}"


def metadata_header(fields: dict) -> str:
    """The block at the top of a copy, as YAML front matter: a line for each field.

    Each value is written the way JSON writes it: text in double quotes with
    awkward characters escaped, a list in square brackets. YAML reads that form
    as it stands, so a title with a colon,
    or an abstract of several paragraphs, cannot break the header, and a
    program without a YAML reader can read each line as JSON.
    """
    lines = [f"{name}: {_on_one_line(value)}" for name, value in fields.items()]
    return "---\n" + "\n".join(lines) + "\n---\n"


class Index:
    """The index of a library folder, read in so that lines can be put right and written back.

    It holds a line for each copy now in the folder, by the copy's file
    name. A line that names anything else is left behind when it is read in,
    and so is a line that cannot be read, so the index never points at
    nothing.
    """

    def __init__(self, library_folder: Path):
        self._file = library_folder / INDEX_FILE_NAME
        copies_in_the_folder = {file.name for file in copies_in(library_folder)}
        self._lines: dict[str, str] = {}
        if self._file.exists():
            # errors="replace": bytes that are not text, in an index damaged by a
            # sync that went wrong, become a mark in their line and stop nothing.
            for line in self._file.read_text(encoding="utf-8", errors="replace").split("\n"):
                try:
                    name = json.loads(line)["file"]
                except (ValueError, TypeError, KeyError):
                    continue  # an empty line, or one that is not what the tool writes
                if isinstance(name, str) and name in copies_in_the_folder:
                    self._lines[name] = line

    def has_a_line_for(self, file_name: str) -> bool:
        return file_name in self._lines

    def put(self, file_name: str, fields: dict) -> None:
        """Give a copy its line, in place of any it had: its file name and its header's fields.

        The header's fields are all of them, a field the user added included.
        In the index `file` is the tool's own name, for the copy's file: a
        field the user called `file` is left out of the line.
        """
        of_the_header = {name: value for name, value in fields.items() if name != "file"}
        self._lines[file_name] = _on_one_line({"file": file_name, **of_the_header})

    def write(self) -> None:
        """Write the index out whole, in the order of the file names, unless it says just this already."""
        text = "".join(self._lines[name] + "\n" for name in sorted(self._lines))
        # Not written when nothing would change: the folder may be synced, and
        # a file written again is a file sent again. The bytes are compared,
        # since that is what is in the file.
        if self._file.exists() and self._file.read_bytes() == text.encode("utf-8"):
            return
        if not self._file.exists() and not text:
            return  # no copies and no index: nothing to say
        _write_whole(self._file, text)


# -- reading a copy back -------------------------------------------------------

# Why a copy is treated as hand-edited, in words for the user.
THE_HEADER_CANNOT_BE_READ = "The header cannot be read."
NO_FINGERPRINT_OF_THE_BODY = "The header holds no fingerprint of the body."
THE_BODY_WAS_CHANGED = "The body is not as the tool wrote it."


@dataclass(frozen=True)
class CopyRead:
    """What reading a copy back out of the library folder gave."""

    fields: dict | None  # the fields of its metadata header; None if it cannot be read
    hand_edited: str  # why it is treated as hand-edited; empty if it is not
    # Everything below the header, exactly as it is in the file. Empty when
    # the header cannot be read: the tool then has no business with the rest.
    body: str = ""

    @property
    def flags(self) -> tuple[str, ...]:
        """The flags its header carries, as the tool last wrote them. Empty if it cannot be read."""
        carried = (self.fields or {}).get("flags")
        if not isinstance(carried, list):
            return ()
        return tuple(flag for flag in FLAGS if flag in carried)

    @property
    def runaway_repetition(self) -> bool:
        """Whether its header carries a warning of runaway repetition. False if it cannot be read."""
        carried = (self.fields or {}).get("warnings")
        if not isinstance(carried, list):
            return False
        return any(
            isinstance(warning, str) and runaway_loops.is_a_warning_of_one(warning)
            for warning in carried
        )


def read_copy(copy: Path) -> CopyRead:
    """Read a copy's metadata header, and see whether its body is as the tool wrote it.

    The body is checked against the fingerprint of it that the header holds.
    A file whose header cannot be read is treated as hand-edited: nothing
    vouches for its body, so the tool must never write over it unasked.
    """
    try:
        # newline="" hands the text over with its line ends as they are in the file.
        with copy.open(encoding="utf-8", newline="") as file:
            text = file.read()
    except (OSError, UnicodeDecodeError):
        return CopyRead(None, THE_HEADER_CANNOT_BE_READ)
    fields, body = front_matter.read(text)
    if fields is None:
        return CopyRead(None, THE_HEADER_CANNOT_BE_READ)
    # Obsidian may write a list with nothing in it as a field with nothing
    # in it. Read back, such a field is an empty list again.
    for name in FIELDS_THAT_ARE_LISTS:
        if name in fields and fields[name] is None:
            fields[name] = []
    if not isinstance(fields.get("body_fingerprint"), str):
        return CopyRead(fields, NO_FINGERPRINT_OF_THE_BODY, body)
    if fields["body_fingerprint"] != fingerprint_of_a_body(body):
        return CopyRead(fields, THE_BODY_WAS_CHANGED, body)
    return CopyRead(fields, "", body)


def with_what_the_user_added(fields: dict, held: dict) -> dict:
    """The tool's fields, and after them every field the header held that is not one of the tool's.

    `fields` is every one of the tool's own, as they are to be written;
    `held` is the fields of the header as it was. Where a field the user
    added has the same name as one of the tool's, the tool's value is the
    one that stays.
    """
    added = {name: value for name, value in held.items() if name not in fields}
    return {**fields, **added}


def put_the_readme_in_place(library_folder: Path) -> None:
    """Make sure the folder's README is there and says what this version of the tool says."""
    wanted = README_SOURCE.read_text(encoding="utf-8")
    readme = library_folder / README_FILE_NAME
    if not readme.exists() or readme.read_text(encoding="utf-8", errors="replace") != wanted:
        _write_whole(readme, wanted)


def _on_one_line(value) -> str:
    """The value as JSON, on a single line whatever is in it."""
    text = json.dumps(value, ensure_ascii=False)
    # JSON writes a new line inside a text as the escape \n, and most invisible
    # characters likewise, but it leaves some as they are. Those are written as
    # escapes too, such as \u2028 for the line separator. `found.group()` is
    # the character the search found; `ord` gives its number.
    return NOT_AS_THEMSELVES.sub(lambda found: f"\\u{ord(found.group()):04x}", text)
