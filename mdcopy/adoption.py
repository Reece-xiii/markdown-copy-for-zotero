"""Taking stock of the library folder: what is there, set against what the catalogue has noted.

The copies in the library folder are the truth; the catalogue is a quick note
of them. They part ways whenever something happens to the folder that the
tool did not do: a copy arrives from another computer, the user edits or
deletes one, or the catalogue itself is lost. Each command therefore begins by
taking stock:

- a copy the catalogue has no note of is **adopted**: read, and noted;
- a copy that has changed since it was noted is read again;
- a copy that was noted and is gone is forgotten, and the attachment it was
  the copy of counts as not converted;
- and, when asked, the index is made to agree with the folder.

A copy is known to have changed by its size and the moment it was last
written, so taking stock of a folder nobody has touched reads no copy at all.
Only files named as copies are looked at (`library.key_in_the_name`).
"""

import os
from dataclasses import dataclass
from pathlib import Path

from mdcopy import catalogue, library
from mdcopy.catalogue import Catalogue, Entry, KnownCopy

GONE_FROM_THE_FOLDER = "Its Markdown copy is gone from the library folder."


@dataclass(frozen=True)
class Stock:
    """What taking stock found that the catalogue had not noted."""

    adopted: list[str]  # the file names of the copies taken in
    gone: list[str]  # the labels of the copies that are no longer there


def take_stock(the_catalogue: Catalogue, library_folder: Path, *, and_the_index: bool) -> Stock:
    """Bring the catalogue's notes into line with the library folder.

    With `and_the_index`, the index is brought into line too: every copy
    whose header can be read has its line, which says what the header says.
    (A copy whose header cannot be read keeps the line it had, if it had
    one.) `status` leaves that out, so that it changes nothing in the folder
    and can be asked while a run is going on.

    The folder has to be there. A folder that is not, on a drive that is not
    plugged in for example, must never be taken for a folder of which every
    copy is gone.
    """
    noted = the_catalogue.copies()
    index = library.Index(library_folder) if and_the_index else None
    to_note = []
    adopted = []
    there = set()
    for file in library.copies_in(library_folder):
        try:
            measures = file.stat()  # the file's size and times, from the operating system
        except OSError:
            continue  # gone since the folder was listed a moment ago
        there.add(file.name)
        before = noted.get(file.name)
        unchanged = before is not None and (before.size, before.last_written) == (
            measures.st_size,
            measures.st_mtime_ns,
        )
        # A copy that nobody has touched is read again only for the sake of
        # its line in the index: when the line is missing, or when `status`
        # read the copy last and so left the line as it was.
        needs_its_line = (
            index is not None
            and before is not None
            and before.header_read
            and not (before.in_the_index and index.has_a_line_for(file.name))
        )
        if unchanged and not needs_its_line:
            continue

        read = library.read_copy(file)
        if index is not None and read.fields is not None:
            index.put(file.name, read.fields)
        to_note.append(_note_of(file, measures, read, in_the_index=index is not None))
        if before is None:
            adopted.append(file.name)

    # The index first, then the notes that say its lines are right: a run
    # that is cut off in between reads these copies again next time.
    if index is not None:
        index.write()
    for note in to_note:
        the_catalogue.note_copy(note)

    gone = []
    keys_there = {library.key_in_the_name(file_name) for file_name in there}
    for file_name, before in noted.items():
        if file_name not in there:
            the_catalogue.forget_copy(file_name)
            # A copy the user renamed, leaving its key in brackets, is there
            # under its new name: the attachment still has its copy.
            if before.attachment_key not in keys_there:
                the_catalogue.record(
                    Entry(
                        before.attachment_key,
                        before.label,
                        catalogue.NOT_CONVERTED,
                        reason=GONE_FROM_THE_FOLDER,
                    )
                )
                gone.append(before.label)
    return Stock(adopted=adopted, gone=gone)


def note_as_written(
    the_catalogue: Catalogue, copy: Path, read: library.CopyRead | None = None
) -> None:
    """Note a copy the tool has just written, or whose header it has just rewritten.

    The copy's line in the index is the tool's doing too, so it is noted as
    right. `read` is what the copy now reads as, where the tool has that to
    hand; left out, the copy is read.
    """
    # `or` gives what stands before it unless that is nothing (None), and
    # then what stands after it.
    read = read or library.read_copy(copy)
    the_catalogue.note_copy(_note_of(copy, copy.stat(), read, in_the_index=True))


def _note_of(
    copy: Path, measures: os.stat_result, read: library.CopyRead, *, in_the_index: bool
) -> KnownCopy:
    """What the catalogue is to note of a copy, from what reading it gave."""
    return KnownCopy(
        file_name=copy.name,
        attachment_key=library.key_in_the_name(copy.name),
        size=measures.st_size,
        last_written=measures.st_mtime_ns,
        header_read=read.fields is not None,
        hand_edited=read.hand_edited,
        in_the_index=in_the_index,
        flags=read.flags,
        runaway_repetition=read.runaway_repetition,
    )
