"""The install script's Python part (spec section K, ticket 19).

`install.bat` fetches Python into the project folder and starts this with it,
from that folder: `python\\python.exe -E -s -m mdcopy.install`. It runs on
Python's own library alone, before the private environment exists, and does
steps 2 to 9 of the install; `install.bat` did step 1, Python.

Run again, it keeps what is sound and does the rest: each step looks at what
is there first. What it asks and what it decides by itself were approved by
the user on 8 December 2026 (the ticket's comment); the last step, which
asks whether to fetch the engine's model files now, is the user's decision
of 9 December 2026 (ticket 25). Two of its decisions are tested
(`tests/test_install.py`): which PyTorch build suits the card, and the
launcher's folder on the user's path. The rest is checked by hand.

What it prints keeps to the forms of `wording.py` (spec SQ-46): short lines,
a question answered yes or no ends "[Y/n]", one that asks for a value ends
with what Enter gives in brackets, a line that says what to do reads
"To ...: ...", and a wait is announced as "About half a minute."
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from mdcopy import wording
from mdcopy.marker_engine import (
    MARKER_PINNED,
    MODEL_FILES_BYTES,
    SURYA_PINNED,
    WITHOUT_ONE_A_PAGE_TAKES,
)
from mdcopy.problems import Problem
from mdcopy.wording import ABOUT_HALF_A_MINUTE, to, what_to_do

# The number of steps, `install.bat`'s first one included. It says so too.
STEPS = 9

# As `mdcopy doctor` counts a GB, so that the two give the same figures.
GB = 2**30


@dataclass(frozen=True)
class Build:
    """One build of PyTorch, from PyTorch's own index."""

    label: str  # what follows the version: "2.13.0+cu130"
    described: str  # what it is for, as it stands after "PyTorch 2.13.0"
    download_bytes: int  # of the wheel for Python 3.12 on Windows, read 8 December 2026
    installed_bytes: int  # on disk, once installed
    tested: bool  # the engine was run on it on the reference machine

    @property
    def index(self) -> str:
        return f"https://download.pytorch.org/whl/{self.label}"


# The installed size of the CUDA 13.0 build was measured on the reference
# machine (2,815 MiB); the CUDA 12.6 build's is estimated from its download,
# in the same proportion, and the processor build's is a guess.
CUDA_13_0 = Build(
    "cu130", "for NVIDIA cards (CUDA 13.0)", 1_915_519_202, 2_815 * 2**20, tested=True
)
CUDA_12_6 = Build(
    "cu126", "for older NVIDIA cards (CUDA 12.6)", 2_594_590_371, 4_000_000_000,
    tested=False,
)
PROCESSOR = Build(
    "cpu", "for the processor alone", 121_933_498,
    600_000_000, tested=False,
)

# Which cards each build reads on, as compute capabilities, from PyTorch's
# own build script for Windows (release 2.13, `cuda_config.bat`): CUDA 12.6
# from 5.0 to 9.0, CUDA 13.0 from 7.5 (cards from 2018 on) to 12.0.
_CUDA_13_0_FROM = (7, 5)
_CUDA_12_6_FROM = (5, 0)
_CUDA_12_6_UP_TO = (9, 0)

# The oldest NVIDIA driver each build runs on, from NVIDIA's release notes of
# the CUDA toolkit (read 8 December 2026): 580 for CUDA 13.x, and 560.76 on
# Windows for CUDA 12.6.
_CUDA_13_0_DRIVER = (580,)
_CUDA_12_6_DRIVER = (560, 76)

# The other packages: Marker, Surya and what they need, and the tool's own
# (79 of them on 8 December 2026). Their download is the sum of the sizes PyPI
# gave for the pinned versions that day, and their room on disk was measured
# in the environment of the confirmation run, PyTorch aside.
_OTHER_PACKAGES_DOWNLOAD_BYTES = 150_000_000
_OTHER_PACKAGES_INSTALLED_BYTES = 739 * 2**20

# Room kept over what the install itself needs.
_SPARE_BYTES = 500_000_000

_ENGINE = (("marker-pdf", MARKER_PINNED), ("surya-ocr", SURYA_PINNED))


@dataclass(frozen=True)
class CardSeen:
    """An NVIDIA card, as the driver's own tool describes it."""

    name: str
    video_memory_mib: int
    compute_capability: tuple[int, int]
    driver: tuple[int, ...]


@dataclass(frozen=True)
class CardVerdict:
    """The build that suits a card, or why none does."""

    build: Build | None
    why_not: str = ""


def cards_in(driver_tool_says: str) -> list[CardSeen]:
    """The cards in what the driver's tool says, asked as `nvidia-smi` is asked here."""
    cards = []
    for line in driver_tool_says.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 4:
            continue
        name, memory, capability, driver = parts
        try:
            card = CardSeen(name, int(memory), _numbers(capability), _numbers(driver))  # type: ignore[arg-type]
        except ValueError:
            continue
        cards.append(card)
    return cards


def build_for(card: CardSeen) -> CardVerdict:
    if card.compute_capability < _CUDA_12_6_FROM:
        return CardVerdict(None, "The card is too old for PyTorch's builds for NVIDIA cards.")
    if card.compute_capability >= _CUDA_13_0_FROM and card.driver >= _CUDA_13_0_DRIVER:
        return CardVerdict(CUDA_13_0)
    in_cuda_12_6 = _CUDA_12_6_FROM <= card.compute_capability <= _CUDA_12_6_UP_TO
    if in_cuda_12_6 and card.driver >= _CUDA_12_6_DRIVER:
        return CardVerdict(CUDA_12_6)
    needed = _CUDA_12_6_DRIVER if in_cuda_12_6 else _CUDA_13_0_DRIVER
    return CardVerdict(
        None,
        f"Its NVIDIA driver {_dotted(card.driver)} is too old for the build that suits the "
        f"card: update the driver to {_dotted(needed)} or later.",
    )


def _dotted(numbers: tuple[int, ...]) -> str:
    return ".".join(f"{number:02d}" if place else str(number) for place, number in enumerate(numbers))


def _numbers(dotted: str) -> tuple[int, ...]:
    return tuple(int(part) for part in dotted.split("."))


def path_with(path: str, folder: str) -> str:
    """The user's path with `folder` at its end, unless it is there already.

    Windows' own separator is `;`, and it reads a folder in the path without
    regard to capitals, with or without a closing backslash.
    """
    if any(_same_folder(entry, folder) for entry in path.split(";")):
        return path
    if not path or path.endswith(";"):
        return path + folder
    return f"{path};{folder}"


def path_without(path: str, folder: str) -> str:
    """The user's path with `folder` taken out wherever it stands, and nothing else changed."""
    entries = path.split(";")
    if not any(_same_folder(entry, folder) for entry in entries):
        return path
    return ";".join(entry for entry in entries if not _same_folder(entry, folder))


def _same_folder(entry: str, folder: str) -> bool:
    return entry.strip().rstrip("\\").casefold() == folder.rstrip("\\").casefold()


def a_new_window_is_needed(on_the_users_path: bool, this_windows_path: str, folder: str) -> bool:
    """Whether the command `mdcopy` will work in a new terminal window and not in this one.

    A window keeps the path it was opened with. So where the launcher's
    `folder` is on the user's path, this window knows the command only if
    its own path has the folder too: not a window opened before the path was
    changed, whether this run changed it or an earlier one did.
    """
    in_this_window = any(_same_folder(entry, folder) for entry in this_windows_path.split(";"))
    return on_the_users_path and not in_this_window


# --- The install itself, checked by hand -------------------------------------


@dataclass(frozen=True)
class _Folders:
    """Where the install puts things, all inside the project folder."""

    project: Path

    @property
    def python(self) -> Path:
        return self.project / "python" / "python.exe"

    @property
    def environment(self) -> Path:
        return self.project / "environment"

    @property
    def environment_python(self) -> Path:
        return self.environment / "Scripts" / "python.exe"

    @property
    def command(self) -> Path:
        return self.project / "command"

    @property
    def download_cache(self) -> Path:
        return self.project / "download-cache"

    @property
    def requirements(self) -> Path:
        return self.project / "requirements"


@dataclass
class _Found:
    """What step 2 found on the computer."""

    card: CardSeen | None
    verdict: CardVerdict | None
    environment_sound: bool
    environment_there: bool
    pytorch: str  # its version as installed, "2.13.0+cu130", or ""
    engine_installed: bool
    library_folder: Path | None
    settings_unreadable: str
    on_the_path: bool


@dataclass
class _Answers:
    build: Build
    library_folder: Path
    on_the_path: bool


def main() -> int:
    folders = _Folders(Path(__file__).resolve().parent.parent)
    try:
        _install(folders)
    except KeyboardInterrupt:
        print(f"\n\nStopped. Nothing is lost.\n  {_TO_GO_ON}", flush=True)
        return 1
    except Problem as problem:
        print(f"\n{problem}", flush=True)
        return 1
    except (OSError, subprocess.SubprocessError) as error:
        # Something on the computer refused: a file in use, a folder that
        # cannot be written, a program that did not answer.
        print(f"\nThe install stopped: {error}\n  {_TO_GO_ON}", flush=True)
        return 1
    return 0


# Said wherever the install stops and can be taken up again.
_TO_GO_ON = to("go on", "run the install script again; it keeps what is in place")


def _install(folders: _Folders) -> None:
    if sys.platform != "win32":
        raise Problem("This install script is for Windows.")
    found = _look_at_this_computer(folders)
    answers = _ask(found)
    _say_what_will_be_downloaded(folders, found, answers)
    _make_the_environment(folders, found)
    _install_the_packages(folders, found, answers)
    _set_the_library_folder(folders, answers)
    _make_the_command(folders, answers)
    model_files_in_place = _fetch_the_model_files(folders)
    _say_what_next(folders, answers, model_files_in_place)


def _step(number: int, what: str) -> None:
    print(f"\nStep {number} of {STEPS}: {what}", flush=True)


def _say(line: str = "") -> None:
    print(f"  {line}" if line else "", flush=True)


def _say_fitting(text: str, indent: str = "  ") -> None:
    """Say a sentence or two, broken into lines that fit the window."""
    for line in wording.fitting(text, indent):
        print(line, flush=True)


# What step 2 found is said in rows: what was looked at, and what was found.
_LOOKED_AT_COLUMN = len("Library folder") + 2


def _row(looked_at: str, found: str) -> None:
    _say(f"{looked_at:<{_LOOKED_AT_COLUMN}}{found}")


def _under_the_row(text: str) -> None:
    _say_fitting(text, "  " + " " * _LOOKED_AT_COLUMN)


# Step 2 ---------------------------------------------------------------------


def _look_at_this_computer(folders: _Folders) -> _Found:
    _step(2, "This computer")

    build = sys.getwindowsversion().build
    _row("Windows", f"Windows {'11' if build >= 22000 else '10'} (build {build})")

    cards = cards_in(_ask_the_driver())
    card = cards[0] if cards else None
    verdict = build_for(card) if card else None
    if card is None:
        # Only this script looks for the card itself, so only it says that
        # none was found; `convert` and `doctor` go by what the engine uses.
        _row("Graphics card", "no NVIDIA graphics card was found, or its driver is missing")
    else:
        _row(
            "Graphics card",
            f"{card.name}, {card.video_memory_mib / 1024:.1f} GB, driver {_dotted(card.driver)}",
        )
        if len(cards) > 1:
            _under_the_row(f"There are {len(cards)} NVIDIA cards; the engine reads on the first.")
        if verdict and verdict.build and not verdict.build.tested:
            _under_the_row(
                "PyTorch's build for it has not been tried with the engine yet; the one "
                "tried is for cards from 2018 on."
            )
        elif verdict and not verdict.build:
            _under_the_row(verdict.why_not)

    free = shutil.disk_usage(folders.project).free
    _row("Disk space", f"{free / GB:.1f} GB free on this drive")

    environment_there = folders.environment.exists()
    environment_sound = environment_there and _environment_is_sound(folders)
    pytorch = _installed_version(folders, "torch") if environment_sound else ""
    engine_installed = environment_sound and all(
        _installed_version(folders, package) == version for package, version in _ENGINE
    )
    if environment_sound:
        _row(
            "Environment",
            "already there"
            + (f", with PyTorch {pytorch}" if pytorch else "")
            + (" and the engine" if engine_installed else ""),
        )
    elif environment_there:
        _row("Environment", "there, but cannot be used; it will be made again")

    library_folder, settings_unreadable = _library_folder_set()
    if library_folder:
        _row("Library folder", f"{library_folder} (already set)")
    if settings_unreadable:
        _row("Settings file", "cannot be read")
        for line in settings_unreadable.splitlines()[1:]:
            _under_the_row(line.strip())

    on_the_path = any(
        _same_folder(entry, str(folders.command)) for entry in _users_path().split(";")
    )
    return _Found(
        card=card,
        verdict=verdict,
        environment_sound=environment_sound,
        environment_there=environment_there,
        pytorch=pytorch,
        engine_installed=engine_installed,
        library_folder=library_folder,
        settings_unreadable=settings_unreadable,
        on_the_path=on_the_path,
    )


def _ask_the_driver() -> str:
    try:
        done = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,compute_cap,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


def _environment_is_sound(folders: _Folders) -> bool:
    """Whether the environment runs, on the Python in the project folder."""
    if not (folders.environment / "pyvenv.cfg").is_file():
        return False
    try:
        done = subprocess.run(
            [str(folders.environment_python), "-E", "-c", "import sys; print(sys.base_prefix)"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if done.returncode != 0:
        return False
    return Path(done.stdout.strip()).resolve() == folders.python.parent.resolve()


def _installed_version(folders: _Folders, package: str) -> str:
    done = subprocess.run(
        [str(folders.environment_python), "-E", "-c",
         "import importlib.metadata as m, sys\n"
         "try: print(m.version(sys.argv[1]))\n"
         "except m.PackageNotFoundError: pass", package],
        capture_output=True, text=True, timeout=120,
    )
    return done.stdout.strip()


def _library_folder_set() -> tuple[Path | None, str]:
    """The library folder in the settings file, and why the file cannot be read, if so."""
    # The tool's own reading of its settings, which needs nothing installed.
    from mdcopy.settings import read_settings, tool_data_folder

    try:
        return read_settings(tool_data_folder(os.environ)).library_folder, ""
    except Problem as problem:
        return None, str(problem)


def _users_path() -> str:
    """The user's own path, as Windows keeps it: the part of the path that is the user's."""
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            value, _ = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            return ""
    return value


# Step 3 ---------------------------------------------------------------------


def _ask(found: _Found) -> _Answers:
    _step(3, "Three questions")
    _say("Press Enter to accept the default, shown in brackets or as a capital letter.")
    _say()
    return _Answers(
        build=_ask_about_the_card(found),
        library_folder=_ask_for_the_library_folder(found),
        # It says what it changes before it is answered: the user's own path.
        on_the_path=_yes_or_no(
            "Add mdcopy to your path, so that it works from any folder?", default=True
        ),
    )


def _ask_about_the_card(found: _Found) -> Build:
    can = found.verdict.build if found.verdict else None
    while True:
        use = _yes_or_no("Use the graphics card to convert PDFs?", default=can is not None)
        if not use:
            if found.card is not None:
                _say(f"{WITHOUT_ONE_A_PAGE_TAKES}.")
            return PROCESSOR
        if can:
            return can
        if found.card is None:
            _say("No NVIDIA graphics card was found.")
            _say(what_to_do("use a card", "install the NVIDIA driver, then run this script again"))
        else:
            _say_fitting(found.verdict.why_not if found.verdict else "")
            _say(what_to_do("use the card", "put that right, then run this script again"))
        _say(what_to_do("install without a card", "answer n"))


def _ask_for_the_library_folder(found: _Found) -> Path:
    default = found.library_folder or Path.home() / "Markdown copies"
    while True:
        asked = wording.for_a_value("Library folder, where the Markdown copies go?", default)
        typed = _read(asked).strip().strip('"')
        if not typed:
            return default
        folder = Path(os.path.expandvars(typed)).expanduser()
        if not folder.is_absolute():
            _say("That is not a whole path.")
            _say(what_to_do("give one", "begin with the drive, as in D:\\Markdown copies"))
        elif folder.exists() and not folder.is_dir():
            _say("That is a file, not a folder.")
            _say(what_to_do("go on", "type another folder"))
        else:
            return folder


def _yes_or_no(question: str, default: bool) -> bool:
    """Ask until the answer is yes or no. Enter alone gives `default`, the capital in the brackets."""
    while True:
        typed = _read(wording.yes_or_no(question, enter_means_yes=default))
        answer = wording.answer_to_yes_or_no(typed, enter_means_yes=default)
        if answer is not None:
            return answer
        _say(wording.ANSWER_Y_OR_N)


def _read(prompt: str) -> str:
    try:
        return input(f"  {prompt}")
    except EOFError:
        raise Problem(
            "No answer could be read, so the install stopped.\n  "
            + to("go on", "run the install script in a terminal window, where it can ask")
        ) from None


# Step 4 ---------------------------------------------------------------------


def _say_what_will_be_downloaded(folders: _Folders, found: _Found, answers: _Answers) -> None:
    _step(4, "What will be downloaded")
    needs_pytorch = found.pytorch != _pytorch_wanted(folders, answers.build)
    downloading = 0
    room = 0
    # A row for each download: what it is, how large, and where it comes from.
    rows = []
    if needs_pytorch:
        rows.append(
            (
                f"PyTorch {_pytorch_version(folders)} {answers.build.described}",
                f"about {_size(answers.build.download_bytes)}",
                "download.pytorch.org",
            )
        )
        downloading += answers.build.download_bytes
        room += answers.build.download_bytes + answers.build.installed_bytes
    else:
        rows.append((f"PyTorch {found.pytorch}", "already installed", ""))
    if not found.engine_installed:
        rows.append(
            (
                "Marker, Surya and the rest",
                f"about {_size(_OTHER_PACKAGES_DOWNLOAD_BYTES)}",
                "pypi.org",
            )
        )
        downloading += _OTHER_PACKAGES_DOWNLOAD_BYTES
        room += _OTHER_PACKAGES_DOWNLOAD_BYTES + _OTHER_PACKAGES_INSTALLED_BYTES
    else:
        rows.append(("Marker, Surya and the rest", "already installed", ""))
    what_column = max(len(what) for what, _, _ in rows) + 3
    size_column = max(len(size) for _, size, _ in rows) + 3
    for what, size, where in rows:
        _say(f"{what:<{what_column}}{size:<{size_column}}{where}".rstrip())

    step_9 = f"Step 9 asks about the engine's model files ({_size(MODEL_FILES_BYTES)}) separately."
    if not downloading:
        _say("Nothing to download: everything is in place.")
        _say(step_9)
        return

    _say(f"In all {_size(downloading)}: {_time_to_fetch(downloading)}.")
    needed = room + _SPARE_BYTES
    free = shutil.disk_usage(folders.project).free
    if free < needed:
        raise Problem(
            f"Not enough disk space on this drive: {needed / GB:.1f} GB needed, "
            f"{free / GB:.1f} GB free.\n  "
            + to("go on", "free some space, then run the install script again")
            + "\n  Or put the project folder on another drive."
        )
    _say(f"Disk space: {needed / GB:.1f} GB needed while it installs, "
         f"{_environment_bytes(answers.build) / GB:.1f} GB afterwards.")
    _say(step_9)
    models_free = shutil.disk_usage(_existing(_model_files_folder())).free
    if models_free < MODEL_FILES_BYTES + _SPARE_BYTES:
        _say(f"Warning: only {models_free / GB:.1f} GB is free where the model files go.")
        _say(what_to_do("fetch them in step 9", "free some space there first"))
    _say()
    if not _yes_or_no("Go on?", default=True):
        raise Problem(
            "Nothing was downloaded.\n  "
            + to("go on", "run the install script again when you are ready")
        )


def _environment_bytes(build: Build) -> int:
    return build.installed_bytes + _OTHER_PACKAGES_INSTALLED_BYTES


def _model_files_folder() -> Path:
    # Where Surya keeps them on Windows, seen on the reference machine.
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "datalab" / "datalab" / "Cache" / "models"


def _existing(folder: Path) -> Path:
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    return folder


def _time_to_fetch(size: int) -> str:
    """How long a download of this size takes: "about 6 minutes at 50 Mbit/s, 28 at 10 Mbit/s"."""
    fast, slow = _minutes(size, 50), _minutes(size, 10)
    return f"about {fast} minute{'' if fast == 1 else 's'} at 50 Mbit/s, {slow} at 10 Mbit/s"


def _minutes(size: int, megabits_a_second: int) -> int:
    return max(1, round(size * 8 / (megabits_a_second * 1_000_000) / 60))


def _pytorch_version(folders: _Folders) -> str:
    """The pinned version of PyTorch, from `requirements/torch.txt`, where it is pinned."""
    for line in (folders.requirements / "torch.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("torch=="):
            return line.removeprefix("torch==").strip()
    raise Problem("requirements/torch.txt does not say which version of PyTorch to install.")


def _pytorch_wanted(folders: _Folders, build: Build) -> str:
    return f"{_pytorch_version(folders)}+{build.label}"


# Step 5 ---------------------------------------------------------------------


def _make_the_environment(folders: _Folders, found: _Found) -> None:
    _step(5, "The private environment")
    if found.environment_sound:
        _say("Already there.")
    else:
        if found.environment_there:
            _say("Removing the one that cannot be used.")
            shutil.rmtree(folders.environment)
        _say(f"Making it. {ABOUT_HALF_A_MINUTE}")
        done = subprocess.run([str(folders.python), "-E", "-s", "-m", "venv",
                               str(folders.environment)])
        if done.returncode != 0 or not _environment_is_sound(folders):
            raise Problem(
                "The private environment could not be made.\n"
                f"  {_TO_GO_ON}\n"
                f"  {to('go on if this comes back', 'delete this folder first')}\n"
                f"  {folders.environment}"
            )
    # This lets the environment's Python find the tool from any folder.
    site_packages = folders.environment / "Lib" / "site-packages"
    (site_packages / "mdcopy-project.pth").write_text(f"{folders.project}\n", encoding="utf-8")


# Step 6 ---------------------------------------------------------------------


def _install_the_packages(folders: _Folders, found: _Found, answers: _Answers) -> None:
    _step(6, "The packages")
    requirements = folders.requirements
    wanted = _pytorch_wanted(folders, answers.build)
    _say("pip, Python's own installer, shows its progress below.")

    _say()
    _say("The tool's own packages:")
    _pip(folders, "-r", str(requirements / "tool.txt"))

    _say()
    if found.pytorch == wanted:
        _say(f"PyTorch {wanted}: already installed.")
    else:
        _say(f"PyTorch {wanted} {answers.build.described}:")
        _pip(folders, "--index-url", answers.build.index, f"torch=={wanted}")

    _say()
    _say(f"The engine, Marker {MARKER_PINNED} with Surya {SURYA_PINNED}:")
    _pip(folders, "-r", str(requirements / "engine.txt"),
         "-c", str(requirements / "engine-constraints.txt"))

    _say()
    _say(f"Checking that the engine loads. {ABOUT_HALF_A_MINUTE}")
    done = subprocess.run(
        [str(folders.environment_python), "-E", "-c",
         "import marker, surya, torch; print(torch.cuda.is_available())"],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        raise Problem(
            "The engine is installed but does not start. Its own words:\n"
            f"{done.stderr.strip()[-2000:]}\n"
            f"  {_TO_GO_ON}\n"
            f"  {to('see what is wrong, if this comes back', 'mdcopy doctor')}"
        )
    if answers.build is not PROCESSOR and done.stdout.strip() != "True":
        _say("Warning: it loads, but PyTorch does not see the graphics card.")
        _say(what_to_do("put it right", "update the NVIDIA driver, then run this script again"))
        _say(what_to_do("see more", "mdcopy doctor"))
    else:
        _say("It loads.")
    shutil.rmtree(folders.download_cache, ignore_errors=True)


def _pip(folders: _Folders, *what: str) -> None:
    # `--isolated` keeps pip's settings on this computer, if any, out of the
    # install, so that it fetches the pinned versions from where it is told.
    done = subprocess.run(
        [str(folders.environment_python), "-E", "-m", "pip", "install", "--isolated",
         "--disable-pip-version-check", "--cache-dir", str(folders.download_cache), *what]
    )
    if done.returncode != 0:
        raise Problem(
            "pip could not install everything; its own words are above.\n  "
            + to("go on", "check the internet connection, then run the install script again")
            + "\n  What is already installed is kept."
        )


# Step 7 ---------------------------------------------------------------------


def _set_the_library_folder(folders: _Folders, answers: _Answers) -> None:
    _step(7, "The library folder")
    done = subprocess.run(
        [str(folders.environment_python), "-E", "-P", "-m", "mdcopy", "settings",
         "library_folder", str(answers.library_folder)],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        for line in (done.stdout + done.stderr).strip().splitlines():
            _say(line)
        raise Problem(
            "The library folder could not be set; the tool's own words are above.\n  "
            + to("go on", "put that right, then run the install script again")
        )
    _say(f"Set: {answers.library_folder}")


# Step 8 ---------------------------------------------------------------------

_LAUNCHER = """@echo off
rem Markdown Copy for Zotero: starts the tool in its private environment.
rem Made by the install script; the folder this is in holds nothing else.
"%~dp0..\\environment\\Scripts\\python.exe" -E -P -m mdcopy %*
"""


def _make_the_command(folders: _Folders, answers: _Answers) -> None:
    _step(8, "The command mdcopy")
    folders.command.mkdir(exist_ok=True)
    (folders.command / "mdcopy.cmd").write_text(_LAUNCHER, encoding="ascii")
    folder = str(folders.command)

    before = _users_path()
    after = path_with(before, folder) if answers.on_the_path else path_without(before, folder)
    if after != before:
        _set_users_path(after)

    if answers.on_the_path:
        _say(f"{'Added to' if after != before else 'Already on'} your path: {folder}")
        _say(what_to_do("undo", "run this script again and answer n to that question"))
    else:
        if after != before:
            _say(f"Taken off your path: {folder}")
        _say(f"The command is in: {folder}")


def _set_users_path(path: str) -> None:
    """Write the user's own path, and tell Windows so that new windows see it."""
    import ctypes
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                        winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            _, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            kind = winreg.REG_EXPAND_SZ
        winreg.SetValueEx(key, "Path", 0, kind, path)
    result = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(  # type: ignore[attr-defined]
        _EVERY_WINDOW, _A_SETTING_CHANGED, 0, "Environment", _UNLESS_IT_HANGS, 5000,
        ctypes.byref(result),
    )


# Windows' own numbers for telling every window that a setting changed:
# HWND_BROADCAST, WM_SETTINGCHANGE and SMTO_ABORTIFHUNG.
_EVERY_WINDOW = 0xFFFF
_A_SETTING_CHANGED = 0x001A
_UNLESS_IT_HANGS = 0x0002


# Step 9 ---------------------------------------------------------------------

def _at_the_first_pdf(them: str = "them") -> str:
    """What becomes of what is not fetched now: the model files ("them"), or the one font file ("it")."""
    return f"The engine fetches {them} at the first PDF, before it converts."


def _fetch_the_model_files(folders: _Folders) -> bool:
    """Ask whether to fetch the engine's model files now, and fetch them. Says whether they are in place."""
    _step(9, "The engine's model files")
    _say(f"Asking the engine which are there. {ABOUT_HALF_A_MINUTE}")
    missing = _what_the_engine_says_is_missing(folders)
    if missing is None:
        _say(f"Nothing is fetched now. {_at_the_first_pdf()}")
        return False
    folder = missing["folder"]
    models_bytes, font_bytes = missing["model_files_bytes"], missing["font_file_bytes"]
    if not missing["model_sets_missing"] and not font_bytes:
        _say("Already there.")
        return True

    if missing["model_sets_missing"]:
        not_there = "Some are not" if models_bytes < MODEL_FILES_BYTES else "Not"
        what, them = f"{not_there} there yet: {_size(models_bytes)}", "them"
        if font_bytes:
            what += f", and a font file, {_size(font_bytes)}"
    else:
        what, them = f"All there but one font file: {_size(font_bytes)}", "it"
    in_all = models_bytes + font_bytes
    _say(f"{what}, from models.datalab.to.")
    # A font file alone is fetched in seconds: no time is given for it.
    if models_bytes:
        _say(f"About{_time_to_fetch(in_all).removeprefix('about')}.")
    if missing["model_sets_missing"]:
        _say(f"Into: {folder}")

    # The font file is small and goes where the packages just went.
    free = shutil.disk_usage(_existing(Path(folder))).free
    if models_bytes and free < models_bytes + _SPARE_BYTES:
        _say(f"Not enough disk space there: {free / GB:.1f} GB free. Nothing is fetched now.")
        _say(what_to_do("fetch them", "free some space there, then run the install script again"))
        _say(f"Otherwise: {_at_the_first_pdf()}")
        return False
    _say()
    try:
        fetch_now = _yes_or_no(f"Fetch {them} now?", default=True)
    except Problem:
        # No answer could be read, as when the answers come from a file that
        # has none for this question. The install itself is done.
        _say()
        _say("No answer could be read.")
        fetch_now = False
    if not fetch_now:
        _say(f"Not fetched. {_at_the_first_pdf(them)}")
        return False

    done = subprocess.run(
        [str(folders.environment_python), "-E", "-P", "-m", "mdcopy.model_files"]
    )
    if done.returncode != 0:
        _say("The fetch did not finish.")
        _say(what_to_do("try again", "run the install script again"))
        _say(f"Otherwise: {_at_the_first_pdf(them)}")
        return False
    _say("Fetched.")
    return True


def _what_the_engine_says_is_missing(folders: _Folders) -> dict | None:
    """What `mdcopy/model_files.py` says is missing; or None, with a line of why, if it did not say."""
    done = subprocess.run(
        [str(folders.environment_python), "-E", "-P", "-m", "mdcopy.model_files", "--missing"],
        capture_output=True, text=True,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode == 0 and lines:
        try:
            # Its answer is the last line; a package may have printed before it.
            return json.loads(lines[-1])
        except ValueError:
            pass
    said = (done.stderr.strip().splitlines() or lines or ["nothing"])[-1]
    _say(f"The engine did not say. Its own last words: {said}")
    return None


def _size(size: int) -> str:
    """A size in words: "3.2 GB" from a GB up; below that "122 MB" or, under a hundred, "14.7 MB".

    A MB is a million bytes, as pip counts a download and as the font file's
    size is given. Sizes below a GB are not said in tenths of a GB: two of
    "0.1 GB" came to "0.3 GB" in the trial of ticket 28.
    """
    if size >= GB:
        return f"{size / GB:.1f} GB"
    megabytes = size / 1_000_000
    return f"{megabytes:.0f} MB" if megabytes >= 100 else f"{megabytes:.1f} MB"


# The end --------------------------------------------------------------------


def _say_what_next(folders: _Folders, answers: _Answers, model_files_in_place: bool) -> None:
    print("\nInstalled.", flush=True)
    _say()
    _say("Next:")
    first = 1
    if answers.on_the_path:
        command = "mdcopy"
        # This window's own path is the one it was opened with (`PATH`, which
        # the script has from the window it runs in). Where the commands
        # already work in this window, there is nothing to open: the steps
        # are the two commands alone (the user, 10 December 2026).
        if a_new_window_is_needed(
            answers.on_the_path, os.environ.get("PATH", ""), str(folders.command)
        ):
            _say("1. Open a new terminal window. mdcopy does not work in this one yet.")
            first = 2
    else:
        # Not on the path: into the launcher's folder first. PowerShell
        # refuses a command typed as a whole path in quotation marks, and
        # both shells take these two (ticket 20; the user, 11 December 2026).
        # `cd` does not change the drive in Command Prompt; the user kept it.
        command = ".\\mdcopy"
        _say(f'1. cd "{folders.command}"')
        first = 2
    # Two commands, each with what it does beside it.
    check = f"{first}. {command} doctor"
    convert = f"{first + 1}. {command} convert <citation-key>"
    column = len(convert) + 3
    _say(f"{check:<{column}}checks that everything is ready")
    _say(f"{convert:<{column}}converts one item")
    if not model_files_in_place:
        _say("   The first PDF waits while the engine fetches what it still needs.")


if __name__ == "__main__":
    sys.exit(main())
