"""`mdcopy doctor`: whether everything a long run needs is in place, and what to do about what is not.

Each check gives a `Finding`: ready, a warning (a run can go ahead, but
something may go wrong or be slow), or not ready (a run cannot go ahead, or
not for every file). The command prints each finding as a row of three
columns (its kind, what was checked, what was found), with what to do on
the lines under it, and a last line that counts what is not ready and the
warnings (the user's layout of 9 December 2026). It succeeds unless
something is not ready. It changes nothing: it reads the settings, sends
Zotero one reading request, asks the engine to describe itself, and writes
a small file in the library folder only to see that it can, removing it at
once.
"""

import shutil
import sys
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Mapping, TextIO

from mdcopy import library, marker_engine, pictures, wording
from mdcopy.engine import TO_FREE_MEMORY, Engine, EngineDescription, EngineFailure
from mdcopy.engine_process import EngineBroke
from mdcopy.settings import (
    TO_CHOOSE_ANOTHER_FOLDER,
    TO_SET_THE_LIBRARY_FOLDER,
    SettingsFileUnreadable,
    read_settings,
    settings_file,
    tool_data_folder,
)
from mdcopy.wording import to
from mdcopy.zotero import HOW_TO_SWITCH_THE_SERVICE_ON, TO_CHECK_ITS_ADDRESS, ZoteroReader

GB = 2**30

# The most memory a long book took on the reference machine, read in
# batches of 100 pages, as the tool reads one by default (spec section E:
# 4.1 to 5.2 GB a batch; in one piece it took 6.4 GB).
_MEMORY_A_LONG_RUN_TOOK_GB = 5.2
# The disk space a long run needs, beyond the engine's model files, where the
# library folder and the tool's own files are: the copies, the log and the
# catalogue with the page batches of the file in hand. For a sense of scale:
# the reference machine's existing folder of 336 Markdown copies, made by
# another tool, takes 131 MB.
_DISK_A_LONG_RUN_NEEDS_GB = 1.0

READY = "Ready"
WARNING = "Warning"
NOT_READY = "Not ready"

# The three columns of a row: the kind, what was checked, what was found.
# The first is as wide as the longest kind and two spaces, the second as the
# longest name of a check and two spaces.
_KIND_COLUMN = len(NOT_READY) + 2
_CHECKED_COLUMN = len("Library folder") + 2
# How long a line of advice may be, so that a row with what stands under it
# fits a window 80 characters wide. A line that holds a path is never broken:
# a path is copied from the window as it stands.
_ADVICE_WIDTH = wording.WIDTH - _KIND_COLUMN


@dataclass(frozen=True)
class Finding:
    """What one check found.

    Its kind; the name of what was checked, as the row gives it; what was
    found, in a few words (empty when there is nothing to add to "Ready");
    and the lines that stand under the row, which say what to do.
    """

    kind: str  # READY, WARNING or NOT_READY
    checked: str
    found: str = ""
    to_do: tuple[str, ...] = ()


def _advice(text: str) -> tuple[str, ...]:
    """A sentence or two of advice, broken into lines that fit under a row. Not for a path."""
    return tuple(
        textwrap.wrap(text, _ADVICE_WIDTH, break_long_words=False, break_on_hyphens=False)
    )


# A line that says what to do reads "To ...: ..." here as everywhere (spec
# SQ-46). How the engine is installed: by the install script, in the tool's own
# folder, the one that holds the `mdcopy` package. Run again, it keeps what
# is sound and finishes the rest (ticket 19).
RUN_THE_INSTALL_AGAIN = (
    to("put it right", "run the install script again; it keeps what is in place"),
    str(Path(__file__).resolve().parent.parent / "install.bat"),
)


def doctor(*, engine: Engine | None, environ: Mapping[str, str], stdout: TextIO) -> int:
    """Run every check and print what each found, as it is found. 1 if anything is not ready."""
    kinds = []
    waiting = _WaitShown(stdout)
    try:
        for finding in _findings(engine, environ, waiting.show):
            kinds.append(finding.kind)
            row = f"{finding.kind:<{_KIND_COLUMN}}{finding.checked:<{_CHECKED_COLUMN}}{finding.found}"
            waiting.over()
            print(row.rstrip(), file=stdout)
            for line in finding.to_do:
                print(" " * _KIND_COLUMN + line, file=stdout)
            stdout.flush()
    finally:
        # The real engine answers from a process of its own: it is ended here.
        if engine is not None:
            engine.close()
    print(file=stdout)
    print(_in_short(kinds.count(NOT_READY), kinds.count(WARNING)), file=stdout)
    return 1 if NOT_READY in kinds else 0


class _WaitShown:
    """A check that takes time says so in its own row, in a terminal window only.

    The row is printed without its kind and without ending the line; when
    the check has its finding, the row is wiped and the finding's row is
    printed in its place. Sent to a file, nothing is printed: a line there
    cannot be taken back.
    """

    def __init__(self, window: TextIO) -> None:
        self._window = window
        self._drawn = 0
        try:
            # Whether the output goes to a terminal window; something that
            # is not a file at all may not have `isatty`.
            self._in_a_terminal_window = window.isatty()
        except (AttributeError, ValueError):
            self._in_a_terminal_window = False

    def show(self, checked: str, doing: str) -> None:
        if self._in_a_terminal_window:
            row = f"{'':<{_KIND_COLUMN}}{checked:<{_CHECKED_COLUMN}}{doing}"
            self._window.write(row)
            self._window.flush()
            self._drawn = len(row)

    def over(self) -> None:
        if self._drawn:
            # "\r" goes back to the start of the line; spaces wipe it.
            self._window.write("\r" + " " * self._drawn + "\r")
            self._drawn = 0


def _in_short(not_ready: int, warnings: int) -> str:
    """The last line: what the checks come to, in the three words the rows use."""
    with_warnings = f"{warnings} warning{'s' if warnings > 1 else ''}"
    if not_ready:
        return f"{not_ready} not ready" + (f", {with_warnings}." if warnings else ".")
    if warnings:
        return f"{READY}, with {with_warnings}."
    return "All ready."


def _findings(
    engine: Engine | None, environ: Mapping[str, str], wait: Callable[[str, str], None]
) -> Iterator[Finding]:
    data_folder = tool_data_folder(environ)
    try:
        settings = read_settings(data_folder)
    except SettingsFileUnreadable as unreadable:
        # Zotero and the library folder are then not checked: where they are
        # is in the settings. Three things stand under the row and no more
        # (the user, 9 December 2026): the file, the line that is wrong,
        # and what to do about it.
        settings = None
        yield Finding(
            NOT_READY,
            "Settings file",
            unreadable.fault,
            (str(unreadable.file), *filter(None, [unreadable.line]), *_advice(unreadable.to_do)),
        )
    else:
        if settings_file(data_folder).exists():
            yield Finding(READY, "Settings file")
        else:
            yield Finding(READY, "Settings file", "none yet; every setting has its default")

    if settings is not None:
        yield _zotero(settings.zotero_address)
        yield from _library_folder(settings.library_folder)
        if settings.library_folder is not None and sys.platform == "win32":
            yield from _path_length(settings.library_folder)

    described = None
    if engine is not None:
        # The real engine starts its own process and loads PyTorch to answer.
        wait("Engine", f"asking it about itself. {wording.ABOUT_HALF_A_MINUTE}")
        try:
            described = engine.describe()
        except (EngineFailure, EngineBroke) as broke:
            yield Finding(
                NOT_READY,
                "Engine",
                "installed, but broke when asked about itself",
                (str(broke), *RUN_THE_INSTALL_AGAIN),
            )
    if described is not None or engine is None:
        yield from _engine(described)

    yield _memory()
    places = [("the tool's own files", data_folder, 0.0)]
    if settings is not None and settings.library_folder is not None:
        places.insert(0, ("the library folder", settings.library_folder, 0.0))
    if (
        described is not None
        and described.model_files_present is False
        and described.model_files_folder is not None
    ):
        places.append(
            ("the engine's model files", described.model_files_folder, described.first_download_gb or 0.0)
        )
    yield from _disk_space(places)


def _zotero(address: str) -> Finding:
    answering = ZoteroReader(address).whether_it_answers()
    if not answering.running:
        return Finding(
            NOT_READY,
            "Zotero",
            f"no answer at {address}",
            (to("put it right", "open Zotero"), TO_CHECK_ITS_ADDRESS),
        )
    if answering.refusal:
        return Finding(
            NOT_READY,
            "Zotero",
            f"refused the request ({answering.refusal})",
            (TO_CHECK_ITS_ADDRESS, "If Zotero says its local service is off:")
            + _advice(" ".join(HOW_TO_SWITCH_THE_SERVICE_ON)),
        )
    if answering.service_off:
        return Finding(
            NOT_READY,
            "Zotero",
            "its local service is switched off",
            _advice(" ".join(HOW_TO_SWITCH_THE_SERVICE_ON)),
        )
    return Finding(READY, "Zotero")


def _engine(described: EngineDescription | None) -> Iterator[Finding]:
    if described is None or not described.installed:
        yield Finding(
            NOT_READY,
            "Engine",
            f"Marker {marker_engine.PINNED_VERSION} is not installed",
            ("PDFs cannot be converted; EPUBs still can.", *RUN_THE_INSTALL_AGAIN),
        )
        return

    engine_named = f"{described.name} {described.version}"
    if not described.pinned_version or described.version == described.pinned_version:
        yield Finding(READY, "Engine", engine_named)
    else:
        yield Finding(
            WARNING,
            "Engine",
            f"{engine_named}; the tool is made for {described.pinned_version}",
            ("It may read differently, or fail.", *RUN_THE_INSTALL_AGAIN),
        )

    if described.model_files_present is True:
        yield Finding(READY, "Model files")
    elif described.model_files_present is False:
        to_fetch = (
            f"; {described.first_download_gb:.1f} GB to fetch"
            if described.first_download_gb is not None
            else ""
        )
        yield Finding(
            WARNING,
            "Model files",
            f"not there yet{to_fetch}",
            ("The first PDF conversion fetches them before it converts anything.",),
        )

    card = described.graphics_card
    if card is None:
        yield Finding(
            WARNING,
            "Graphics card",
            # Not "none found": the engine says whether it can use a card,
            # not whether the computer has one.
            "not in use",
            (
                f"{marker_engine.WITHOUT_ONE_A_PAGE_TAKES}.",
                to("use one", "run the install script again"),
            ),
        )
    elif card.video_memory_gb is None:
        yield Finding(READY, "Graphics card", f"{card.name}, shares the computer's memory")
    else:
        yield Finding(READY, "Graphics card", f"{card.name}, {card.video_memory_gb:.1f} GB")


def _memory() -> Finding:
    can_need = f"a long book can need {_MEMORY_A_LONG_RUN_TOOK_GB} GB"
    free = free_memory_bytes()
    if free is None:
        return Finding(WARNING, "Memory", f"could not be measured; {can_need}")
    if free / GB < _MEMORY_A_LONG_RUN_TOOK_GB:
        return Finding(
            WARNING,
            "Memory",
            f"{free / GB:.1f} GB free; {can_need}",
            (f"{TO_FREE_MEMORY}, or lower page_batch_size",),
        )
    return Finding(READY, "Memory", f"{free / GB:.1f} GB free")


def _disk_space(places: list[tuple[str, Path, float]]) -> Iterator[Finding]:
    """For each drive the places are on: whether enough of it is free.

    A place is what it holds, its folder, and how many GB it needs beyond
    what any drive in use needs. A folder not made yet is on the drive of
    the nearest folder that is there. With one drive in use the row gives
    the figure alone; with several, each row says what its drive holds.
    """
    drives: dict[int, list[tuple[str, Path, float]]] = {}
    for holds, folder, needs_gb in places:
        there = _nearest_that_is_there(folder)
        if there is not None:
            # `st_dev` names the drive a file or folder is on.
            drives.setdefault(there.stat().st_dev, []).append((holds, there, needs_gb))
    for on_the_drive in drives.values():
        free_gb = free_disk_bytes(on_the_drive[0][1]) / GB
        needs_gb = _DISK_A_LONG_RUN_NEEDS_GB + sum(needs for _, _, needs in on_the_drive)
        what = [holds for holds, _, _ in on_the_drive]
        holds = ", ".join(what[:-1]) + " and " + what[-1] if len(what) > 1 else what[0]
        which_drive = f" (the drive with {holds})" if len(drives) > 1 else ""
        if free_gb < needs_gb:
            yield Finding(
                WARNING,
                "Disk space",
                f"{free_gb:.1f} GB free; a long run needs {needs_gb:.1f} GB{which_drive}",
                _advice(to("put it right", f"make room on the drive that holds {holds}")),
            )
        else:
            yield Finding(READY, "Disk space", f"{free_gb:.1f} GB free{which_drive}")


def _nearest_that_is_there(folder: Path) -> Path | None:
    """The folder itself if it is there, or else the nearest folder it is in that is there."""
    return next((one for one in (folder, *folder.parents) if one.exists()), None)


# -- the computer's own measures; the tests put fixed numbers in their place ------


def free_memory_bytes() -> int | None:
    """How much of the computer's memory is free for a program to use, or None if it cannot be told."""
    if sys.platform == "win32":
        import ctypes

        # Windows fills in this record when asked (GlobalMemoryStatusEx).
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return status.ullAvailPhys
    # Linux says it in a file of its own; other systems are not measured.
    try:
        with open("/proc/meminfo", encoding="ascii") as meminfo:
            for line in meminfo:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024  # given in kB
    except (OSError, ValueError):
        pass
    return None


def free_disk_bytes(folder: Path) -> int:
    """How much space is free on the drive this folder is on."""
    return shutil.disk_usage(folder).free


# How long the way from the library folder to a file of the tool's can be:
# to a copy, a backslash and its name; to a kept picture, a backslash, the
# copy's subfolder (its name without ".md"), a backslash and a picture's name
# of a page in the thousands. A whole path must stay within Windows' limit of
# 260 characters, the mark that ends it included, which many Windows
# programs still keep to.
_LONGEST_COPY_NAME = "x" * (library.LONGEST_FILE_NAME - len(".md")) + ".md"
_LONGEST_WAY_TO_A_COPY = len("/" + _LONGEST_COPY_NAME)
_LONGEST_WAY_TO_A_PICTURE = len(
    "/" + library.pictures_folder_of(_LONGEST_COPY_NAME) + "/"
    + pictures.name_in_a_pdf_copy(9999, 99, "jpeg")
)
_WINDOWS_LONGEST_PATH = 259  # 260 characters, the mark that ends a path included


def _library_folder(library_folder: Path | None) -> Iterator[Finding]:
    if library_folder is None:
        yield Finding(
            NOT_READY,
            "Library folder",
            "not set",
            (TO_SET_THE_LIBRARY_FOLDER,),
        )
        return

    if library_folder.is_dir():
        refused = _cannot_write_in(library_folder)
        if refused:
            yield Finding(
                NOT_READY,
                "Library folder",
                "cannot be written to",
                (str(library_folder), refused, TO_CHOOSE_ANOTHER_FOLDER),
            )
        else:
            yield Finding(READY, "Library folder", str(library_folder))
    elif library_folder.exists():
        yield Finding(
            NOT_READY,
            "Library folder",
            "a file, not a folder",
            (str(library_folder), TO_CHOOSE_ANOTHER_FOLDER),
        )
    else:
        # mdcopy convert makes it, with the folders it is in, inside the
        # nearest folder that is there.
        nearest = _nearest_that_is_there(library_folder.parent)
        if nearest is None:  # as on a drive that is not plugged in
            refused = f"{library_folder.anchor or library_folder} is not there"
        elif not nearest.is_dir():
            refused = f"{nearest} is a file, not a folder"
        else:
            refused = _cannot_write_in(nearest)
        if refused:
            yield Finding(
                NOT_READY,
                "Library folder",
                "not there, and cannot be made",
                (str(library_folder), refused, TO_CHOOSE_ANOTHER_FOLDER),
            )
        else:
            yield Finding(
                READY, "Library folder", f"{library_folder} (made at the first conversion)"
            )


def _path_length(library_folder: Path) -> Iterator[Finding]:
    """A warning when a path in the library folder can pass Windows' limit. Nothing otherwise.

    The settings give the folder as its full path, even one typed as a short way.
    """
    length = len(str(library_folder))
    to_a_copy = length + _LONGEST_WAY_TO_A_COPY
    to_a_picture = length + _LONGEST_WAY_TO_A_PICTURE
    if to_a_picture <= _WINDOWS_LONGEST_PATH:
        return
    if to_a_copy > _WINDOWS_LONGEST_PATH:
        reach = f"a Markdown copy's path can reach {to_a_copy}"
    else:
        reach = f"a kept picture's path can reach {to_a_picture}"
    yield Finding(
        WARNING,
        "Path length",
        f"{length} characters; {reach}",
        (
            "Many Windows programs cannot open a path of 260 characters or more.",
            "A library folder whose path is "
            f"{_WINDOWS_LONGEST_PATH - _LONGEST_WAY_TO_A_PICTURE} characters or shorter is safe.",
            TO_CHOOSE_ANOTHER_FOLDER,
        ),
    )


def _cannot_write_in(folder: Path) -> str:
    """Why a file cannot be made in this folder; empty if it can.

    A file is made and removed again at once: on Windows, asking whether a
    folder may be written to does not say whether it can be.
    """
    try:
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError as refusal:
        return refusal.strerror or str(refusal)
    return ""
