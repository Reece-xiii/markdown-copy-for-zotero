"""Keeping in step with Zotero: what `mdcopy refresh` does in the library folder.

Every copy in the folder is set against what Zotero says now of the
attachment it was made from. Where the header would say something else, the
header is rewritten, and with it the copy's line in the index. Nothing is
converted, no file is renamed, and no body is touched.

Zotero is read whole each time, and the fields are compared one by one.
Nothing goes by Zotero's version numbers: they miss a renamed collection, and
in a folder shared between two computers they are not even the same numbers
(spec SQ-34).

Whose the fields of a header are (spec SQ-35): the tool owns the fields it
writes, and for those Zotero wins. A field the user added is kept, after the
tool's own. A header the tool cannot read is left alone.

This module does the work and says what it did; `cli.py` puts that into words.
"""

import dataclasses
import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from mdcopy import adoption, library
from mdcopy.catalogue import Catalogue, ReadingOfZotero
from mdcopy.library import CopyRead
from mdcopy.zotero import Attachment


@dataclass(frozen=True)
class Rewritten:
    """One copy whose header was rewritten."""

    label: str  # the copy's name without ".md"
    changed: tuple[str, ...]  # the names of the fields that now say something else
    flags_gained: tuple[str, ...]
    flags_lost: tuple[str, ...]


@dataclass(frozen=True)
class Refreshed:
    """What bringing the library folder into step with Zotero did."""

    rewritten: list[Rewritten]
    left_as_they_are: int  # copies whose header already said what Zotero says
    not_readable: list[str]  # the labels of the copies whose header cannot be read
    flagged: dict[str, int]  # how many copies now carry each flag
    without_a_copy: int  # attachments in Zotero that have no copy in the folder


def bring_the_folder_into_step(
    the_catalogue: Catalogue,
    library_folder: Path,
    attachments: Sequence[Attachment],
    *,
    today: datetime.date,
) -> Refreshed:
    """Bring every copy's header, and the index, up to date with Zotero.

    `attachments` is every attachment Zotero now has that the tool
    undertakes to convert. A copy whose key is not among them is orphaned.
    The catalogue is told what was found, for `mdcopy status` to show.
    """
    in_zotero = {attachment.key: attachment for attachment in attachments}
    rewritten: list[Rewritten] = []
    left_as_they_are = 0
    not_readable: list[str] = []
    flagged = {flag: 0 for flag in library.FLAGS}
    with_a_copy = set()  # the keys of the attachments that have a copy in the folder
    # No folder yet means no copies yet.
    if library_folder.is_dir():
        index = library.Index(library_folder)
        to_note = []
        for file in library.copies_in(library_folder):
            key = library.key_in_the_name(file.name)
            with_a_copy.add(key)
            # `.get` gives None for a key Zotero no longer has.
            step = _bring_into_step(file, in_zotero.get(key))
            label = file.name.removesuffix(".md")
            for flag in step.copy.flags:
                flagged[flag] += 1
            if step.copy.fields is None:
                not_readable.append(label)
            elif not step.changed:
                left_as_they_are += 1
            else:
                index.put(file.name, step.copy.fields)
                to_note.append((file, step.copy))
                before, now = step.flags_before, step.copy.flags
                rewritten.append(
                    Rewritten(
                        label,
                        step.changed,
                        flags_gained=tuple(flag for flag in now if flag not in before),
                        flags_lost=tuple(flag for flag in before if flag not in now),
                    )
                )
        # The index first, then the notes that say its lines are right: if
        # the command is cut off in between, the next one reads these copies
        # again and puts their lines right (see `adoption.take_stock`).
        index.write()
        for file, read in to_note:
            adoption.note_as_written(the_catalogue, file, read)
        library.put_the_readme_in_place(library_folder)

    # One set of keys taken away from another leaves the keys that are only
    # in the first: the attachments Zotero has and the folder has no copy of.
    without_a_copy = len(set(in_zotero) - with_a_copy)
    the_catalogue.note_reading_of_zotero(ReadingOfZotero(today, without_a_copy))
    return Refreshed(rewritten, left_as_they_are, not_readable, flagged, without_a_copy)


def is_stale(fields: dict, attachment: Attachment) -> bool | None:
    """Whether the attachment's file has changed since the copy with this header was made.

    None when there is no telling: the header holds no fingerprint of the
    source, or the file has none now, as a linked file that was moved away.
    """
    recorded = fields.get("source_fingerprint")
    now = library.fingerprint_of_the_source(attachment)
    if not isinstance(recorded, str) or now is None:
        return None
    return recorded != now


# -- one copy --------------------------------------------------------------------


@dataclass(frozen=True)
class _Step:
    """What bringing one copy into step with Zotero did."""

    copy: CopyRead  # the copy as it now reads
    # The names of the tool's fields that were rewritten. No names means
    # that the file was left exactly as it was.
    changed: tuple[str, ...] = ()
    flags_before: tuple[str, ...] = ()  # the flags its header carried until now


def _bring_into_step(copy: Path, attachment: Attachment | None) -> _Step:
    """Bring one copy's header up to date with Zotero. The body is never touched.

    `attachment` is what Zotero now says of the attachment the copy was made
    from, or None if Zotero no longer has it. A copy whose header cannot be
    read is left exactly as it is.

    The header is rewritten only when a field would say something else. The
    version number alone never counts: it is one Zotero installation's own,
    and two computers that share a folder would otherwise rewrite each
    other's headers for ever (spec SQ-34).
    """
    read = library.read_copy(copy)
    if read.fields is None:
        return _Step(read)
    wanted = _fields_in_step(read.fields, attachment, hand_edited=bool(read.hand_edited))
    changed = tuple(
        name
        for name in library.THE_TOOLS_FIELDS
        if name != "zotero_version"
        and (name not in read.fields or read.fields[name] != wanted[name])
    )
    if not changed:
        return _Step(read, flags_before=read.flags)
    library.rewrite_header(copy, wanted, read)
    # `replace` gives a copy of the record with this one field changed.
    return _Step(dataclasses.replace(read, fields=wanted), changed, flags_before=read.flags)


def _fields_in_step(held: dict, attachment: Attachment | None, *, hand_edited: bool) -> dict:
    """The fields a copy's header should hold, given the ones it holds and what Zotero says.

    What Zotero says of the work is taken from Zotero. What the conversion
    recorded stays as it is in the header: the tool has no other record of
    it. A field the tool did not write is kept, after the tool's own. For a
    copy whose attachment Zotero no longer has, everything stays as it was
    but the flags.
    """
    from_zotero = library.fields_from_zotero(attachment) if attachment else {}
    fields: dict = {}
    for name in library.THE_TOOLS_FIELDS:
        if name in from_zotero:
            fields[name] = from_zotero[name]
        elif name == "flags":
            fields[name] = _flags_in_step(held, attachment, hand_edited=hand_edited)
        elif name == "zotero_version" and attachment is not None:
            fields[name] = attachment.item.version
        else:
            # One of the tool's fields that the header has lost is written
            # as nothing: the tool cannot know what it said.
            fields[name] = held.get(name, [] if name in library.FIELDS_THAT_ARE_LISTS else None)
    return library.with_what_the_user_added(fields, held)


def _flags_in_step(held: dict, attachment: Attachment | None, *, hand_edited: bool) -> list[str]:
    """The flags a copy should carry. `held` is the fields its header holds."""
    carried = held.get("flags") if isinstance(held.get("flags"), list) else []
    # A set holds each flag once; `set()` makes an empty one.
    flags = set()
    if hand_edited:
        flags.add(library.HAND_EDITED)
    if attachment is None:
        flags.add(library.ORPHANED)
        # What only Zotero could say stays as it was last known.
        flags.update(flag for flag in (library.STALE, library.PARENTLESS) if flag in carried)
    else:
        if attachment.parentless:
            flags.add(library.PARENTLESS)
        if attachment.file is None or not attachment.file.is_file():
            flags.add(library.FILE_MISSING)
        stale = is_stale(held, attachment)
        # Where there is no telling, the flag stays as it was.
        if stale or (stale is None and library.STALE in carried):
            flags.add(library.STALE)
    return [flag for flag in library.FLAGS if flag in flags]
