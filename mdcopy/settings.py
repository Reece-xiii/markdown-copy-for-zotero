"""The settings: where the tool keeps its own files, and what the settings file says.

The settings file is one plain file in the tool data folder, with a line for
each setting: a name, an equals sign and a value. A setting the file does not
mention has its default. The settings are defaults for copies made from now
on: a change leaves the copies already made as they are, and each copy's
header records how it was made.

`SETTINGS` is the one list of the settings, with what each allows, its
default and its line of explanation. Reading the file, `mdcopy settings`'s
listing and a change of one setting all go by it.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from mdcopy.engine import BALANCED_MODE, BALANCED_MODE_EXPLAINED, FORCED_OCR_ON
from mdcopy.problems import Problem
from mdcopy.wording import WIDTH, fitting, to, what_to_do

SETTINGS_FILE_NAME = "settings.txt"

# Zotero's own default for its local service.
DEFAULT_ZOTERO_ADDRESS = "http://localhost:23119"

# How many pages of a PDF the engine is given at a time.
DEFAULT_PAGE_BATCH_SIZE = 100
# How many minutes the engine may make no progress on a file before it is skipped.
DEFAULT_MINUTES_BEFORE_A_SKIP = 15

# How far in from the left and the right edge of a PDF page the side margins
# reach, in percent of its width: text lying wholly inside one is left out.
# At the top and the bottom the rule is the same and leaves nothing out as
# installed: what stands there is mostly running headers and footers, which
# the engine leaves out by its own labels, and chapter labels, which must stay.
DEFAULT_MARGIN_SIDES = 8
DEFAULT_MARGIN_TOP = 0
DEFAULT_MARGIN_BOTTOM = 0
# The widest a margin can be set, in percent of the page.
WIDEST_MARGIN = 25
# A margin's unit, which stands after its value wherever the tool shows it.
PERCENT = "%"

# The two words of a setting that is either off or on.
OFF, ON = "off", "on"
# The two words of keep pictures: none of them, or every one.
ALL = "all"


@dataclass(frozen=True)
class Settings:
    library_folder: Path | None
    zotero_address: str
    page_batch_size: int = DEFAULT_PAGE_BATCH_SIZE
    minutes_before_a_skip: int = DEFAULT_MINUTES_BEFORE_A_SKIP
    keep_pictures: bool = False
    mathematics_reading: bool = False
    reading_mode: str = FORCED_OCR_ON
    low_video_memory: bool = False
    margin_sides: int = DEFAULT_MARGIN_SIDES
    margin_top: int = DEFAULT_MARGIN_TOP
    margin_bottom: int = DEFAULT_MARGIN_BOTTOM


@dataclass(frozen=True)
class Setting:
    """One setting: its name in the file, what it allows, its default and its line of explanation."""

    name: str
    default: str  # as it would be written in the file; empty for "not set"
    allowed: str  # the values it allows, in words, for messages
    explanation: str
    # Given a value as typed, gives the value as it is to be written, or
    # None if the setting does not allow it.
    understood: Callable[[str], str | None]
    # Whether what it allows is a few values, short enough to stand in the
    # row `mdcopy settings` gives it.
    few_values: bool = False
    # What stands after its value wherever the tool shows it: "%" for a
    # margin, which is shown as "8%". The settings file and a copy's header
    # hold the value alone.
    unit: str = ""


def _off_or_on(value: str) -> str | None:
    return value.casefold() if value.casefold() in (OFF, ON) else None


def _off_or_all(value: str) -> str | None:
    return value.casefold() if value.casefold() in (OFF, ALL) else None


def _a_reading_mode(value: str) -> str | None:
    # Capital letters do not count; the mode is written as the tool spells it,
    # with "OCR" in capitals.
    return next(
        (mode for mode in (FORCED_OCR_ON, BALANCED_MODE) if value.casefold() == mode.casefold()),
        None,
    )


def _a_whole_number_above_nought(value: str) -> str | None:
    return _a_whole_number_from(1, value)


def _five_minutes_or_more(value: str) -> str | None:
    # The real engine can go nearly 3 minutes without a step while it is
    # still working (seen on the reference machine, 7 December 2026).
    return _a_whole_number_from(5, value)


def _a_margin(value: str) -> str | None:
    # Typed, or written by hand in the settings file, with or without its
    # percent sign: "8" and "8%" are the same margin.
    return _a_whole_number_from(0, value.removesuffix(PERCENT), most=WIDEST_MARGIN)


def _a_whole_number_from(least: int, value: str, most: int | None = None) -> str | None:
    # `isdecimal` is true only for digits and nothing else, so "-5", "12.5"
    # and a word are refused before `int` is asked. `isascii` keeps out the
    # digits of other scripts, which `isdecimal` would let in.
    if value.isascii() and value.isdecimal() and int(value) >= least:
        if most is None or int(value) <= most:
            return str(int(value))
    return None


def _a_web_address(value: str) -> str | None:
    return value if value.startswith(("http://", "https://")) else None


def _a_folder(value: str) -> str | None:
    # Any text names a folder; where it is need not exist yet, because
    # `convert` makes it. Only nothing at all is refused. A folder given as
    # a short way from the current folder, such as "copies" or "~\copies"
    # (`~` is the user's own folder), is taken as its full path: the tool is
    # started from other folders too.
    return str(Path(value).expanduser().absolute()) if value else None


_A_MARGIN_CAN_BE = f"a whole number from 0{PERCENT} to {WIDEST_MARGIN}{PERCENT}"
# What the two margins at the top and the bottom say after their first
# sentence (the user's words, 10 December 2026): the margins come after the
# engine's own labels, and 0 there must not read as "headers are kept".
_AT_THE_TOP_AND_THE_BOTTOM = (
    "Running headers and footers are left out already. This is for anything else at that "
    "edge. 0 turns this setting off."
)

SETTINGS = (
    Setting(
        "library_folder",
        default="",
        allowed="a folder",
        explanation=(
            "The folder the Markdown copies are written to. Changing it moves nothing: "
            "the Markdown copies stay where they are, and those already in the new folder "
            "are taken in as they are."
        ),
        understood=_a_folder,
    ),
    Setting(
        "keep_pictures",
        default=OFF,
        allowed="off, all",
        few_values=True,
        explanation=(
            "Whether the pictures in a file are kept, in a subfolder beside its Markdown copy. "
            "Off leaves a one-line note where each picture was."
        ),
        understood=_off_or_all,
    ),
    Setting(
        "mathematics_reading",
        default=OFF,
        allowed="off, on",
        few_values=True,
        explanation=(
            "Whether formulas inside lines of text are read as mathematics. It acts on pages read "
            "from the image; in balanced mode, a page whose words come from the PDF's own text is "
            "not affected. Turn it on for a book whose sentences carry formulas; off keeps Greek "
            "words in Greek letters. Display formulas are always written as LaTeX."
        ),
        understood=_off_or_on,
    ),
    Setting(
        "reading_mode",
        default=FORCED_OCR_ON,
        allowed=f"{FORCED_OCR_ON}, {BALANCED_MODE}",
        few_values=True,
        explanation=(
            "How the words of a PDF's pages are read. Forced OCR on reads every page from its "
            f"image. Balanced mode: {BALANCED_MODE_EXPLAINED}"
        ),
        understood=_a_reading_mode,
    ),
    Setting(
        "page_batch_size",
        default=str(DEFAULT_PAGE_BATCH_SIZE),
        allowed="a whole number of pages, 1 or more",
        explanation=(
            "How many pages of a long PDF the engine reads at a time. Fewer pages use less "
            "memory."
        ),
        understood=_a_whole_number_above_nought,
    ),
    Setting(
        "minutes_before_a_skip",
        default=str(DEFAULT_MINUTES_BEFORE_A_SKIP),
        allowed="a whole number of minutes, 5 or more",
        explanation=(
            "How long the engine may report no progress on a file before the file is skipped "
            "and the run goes on. It is 5 or more because the engine can be silent for "
            "nearly 3 minutes while it is still working."
        ),
        understood=_five_minutes_or_more,
    ),
    Setting(
        "low_video_memory",
        default=OFF,
        allowed="off, on",
        few_values=True,
        explanation=(
            "On makes the engine read fewer pages at once, for a graphics card with little "
            "memory. It is slower."
        ),
        understood=_off_or_on,
    ),
    Setting(
        "margin_sides",
        default=str(DEFAULT_MARGIN_SIDES),
        allowed=_A_MARGIN_CAN_BE,
        explanation=(
            "Text of a PDF page lying wholly within this percent of the page's width from its "
            "left or right edge is left out of the Markdown copy, such as a stamp printed down "
            "the side. 0 turns this setting off."
        ),
        understood=_a_margin,
        unit=PERCENT,
    ),
    Setting(
        "margin_top",
        default=str(DEFAULT_MARGIN_TOP),
        allowed=_A_MARGIN_CAN_BE,
        explanation=(
            "Text of a PDF page lying wholly within this percent of the page's height from its "
            f"top edge is left out of the Markdown copy. {_AT_THE_TOP_AND_THE_BOTTOM}"
        ),
        understood=_a_margin,
        unit=PERCENT,
    ),
    Setting(
        "margin_bottom",
        default=str(DEFAULT_MARGIN_BOTTOM),
        allowed=_A_MARGIN_CAN_BE,
        explanation=(
            "Text of a PDF page lying wholly within this percent of the page's height from its "
            f"bottom edge is left out of the Markdown copy. {_AT_THE_TOP_AND_THE_BOTTOM}"
        ),
        understood=_a_margin,
        unit=PERCENT,
    ),
    Setting(
        "zotero_address",
        default=DEFAULT_ZOTERO_ADDRESS,
        allowed=f"a web address, like {DEFAULT_ZOTERO_ADDRESS}",
        explanation=(
            "The address of Zotero's local service. Change it only if Zotero has been set "
            "to use another."
        ),
        understood=_a_web_address,
    ),
)

# A setting by its name.
_BY_NAME = {setting.name: setting for setting in SETTINGS}
SETTING_NAMES = tuple(_BY_NAME)


def as_shown(name: str, value: str) -> str:
    """A setting's value as the tool shows it: with its unit, where it has one ("8%" for a margin)."""
    return f"{value}{_BY_NAME[name].unit}"


def tool_data_folder(environ: Mapping[str, str]) -> Path:
    """The folder for the tool's own files, in the per-user place the operating system provides.

    `environ` is the set of named values the operating system hands every
    program (its "environment"). `MDCOPY_DATA_DIR` in it names another folder;
    the tests use that.
    """
    chosen = environ.get("MDCOPY_DATA_DIR")
    if chosen:
        return Path(chosen)
    if sys.platform == "win32":
        base = environ.get("LOCALAPPDATA")
        return Path(base) / "mdcopy" if base else Path.home() / "AppData" / "Local" / "mdcopy"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "mdcopy"
    base = environ.get("XDG_DATA_HOME")
    return Path(base) / "mdcopy" if base else Path.home() / ".local" / "share" / "mdcopy"


def settings_file(data_folder: Path) -> Path:
    return data_folder / SETTINGS_FILE_NAME


LIBRARY_FOLDER_NOT_SET = "The library folder is not set."
# The command that names the library folder, as every line that gives it has it.
NAMING_THE_LIBRARY_FOLDER = 'mdcopy settings library_folder "<folder>"'
TO_SET_THE_LIBRARY_FOLDER = to("set it", NAMING_THE_LIBRARY_FOLDER)
# What to do about a library folder that will not serve.
TO_CHOOSE_ANOTHER_FOLDER = to("choose another", NAMING_THE_LIBRARY_FOLDER)

# What a change of any setting means for the copies.
FOR_COPIES_MADE_FROM_NOW_ON = "For Markdown copies made from now on."


def read_settings(data_folder: Path) -> Settings:
    """Read the settings file. A setting it does not mention keeps its default.

    A line the tool cannot read stops it, with a message that names the line.
    It never carries on with a default in place of a line it did not understand.
    """
    values = _values_in_force(data_folder)
    library_folder = values["library_folder"]
    return Settings(
        library_folder=Path(library_folder) if library_folder else None,
        zotero_address=values["zotero_address"],
        page_batch_size=int(values["page_batch_size"]),
        minutes_before_a_skip=int(values["minutes_before_a_skip"]),
        keep_pictures=values["keep_pictures"] == ALL,
        mathematics_reading=values["mathematics_reading"] == ON,
        reading_mode=values["reading_mode"],
        low_video_memory=values["low_video_memory"] == ON,
        margin_sides=int(values["margin_sides"]),
        margin_top=int(values["margin_top"]),
        margin_bottom=int(values["margin_bottom"]),
    )


def listing_of_the_settings(data_folder: Path) -> str:
    """What `mdcopy settings` shows: a row for each setting, with its value.

    Where a setting allows only a few values, the row gives them too. What
    a setting does is one step away, `mdcopy settings <name>` (the user's
    choice of 9 December 2026, spec SQ-46).
    """
    values = {
        name: as_shown(name, value) if value else "(not set)"
        for name, value in _values_in_force(data_folder).items()
    }
    name_column = max(len(name) for name in SETTING_NAMES) + 3
    value_column = max(len(values[setting.name]) for setting in SETTINGS if setting.few_values) + 3
    lines = [
        f"Settings file: {settings_file(data_folder)}",
        "",
        f"{'Setting':<{name_column}}{'Value':<{value_column}}Can be",
    ]
    for setting in SETTINGS:
        can_be = setting.allowed if setting.few_values else ""
        row = f"{setting.name:<{name_column}}{values[setting.name]:<{value_column}}{can_be}"
        lines.append(row.rstrip())
    lines += [
        "",
        what_to_do("see what a setting does", "mdcopy settings <name>"),
        what_to_do("change one", "mdcopy settings <name> <value>"),
    ]
    return "\n".join(lines)


def one_setting_explained(data_folder: Path, name: str) -> str:
    """What `mdcopy settings <name>` shows: the setting's value, what it can be, and what it does."""
    setting = _setting_called(name)
    value = _values_in_force(data_folder)[name]
    value = as_shown(name, value) if value else "(not set)"
    can_be = f"  Can be: {setting.allowed}."
    default = f"Default: {as_shown(name, setting.default) if setting.default else 'not set'}."
    # On one line where they fit; a web address makes them too long for it.
    both = [f"{can_be} {default}"] if len(f"{can_be} {default}") <= WIDTH else [can_be, f"  {default}"]
    return "\n".join(
        [
            f"{name} = {value}",
            *both,
            *fitting(setting.explanation, "  "),
            # The library folder's own line, as every message that gives it has it.
            "  "
            + to(
                "change it",
                NAMING_THE_LIBRARY_FOLDER
                if name == "library_folder"
                else f"mdcopy settings {name} <value>",
            ),
        ]
    )


def _setting_called(name: str) -> Setting:
    setting = _BY_NAME.get(name)
    if setting is None:
        raise Problem(
            f'There is no setting called "{name}".\n  ' + to("see the settings", "mdcopy settings")
        )
    return setting


def change_a_setting(data_folder: Path, name: str, typed: str) -> str:
    """Change one setting in the settings file, and give back what to tell the user.

    A name or a value the tool does not understand is refused, and nothing
    is written. Neither is anything written if the file has a line the tool
    cannot read: that line is named instead.
    """
    setting = _setting_called(name)
    value = setting.understood(typed.strip())
    if value is None:
        raise Problem(
            f'The setting {name} cannot be "{typed}".\n  It can be: {setting.allowed}.'
        )

    file = settings_file(data_folder)
    # Every line of the file as it is, empty ones and spaces included, so
    # that only the one line changes.
    lines = _lines_of(file)
    numbered = _numbered(lines)
    _values_in_lines(file, numbered)  # stops at a line the tool cannot read
    # `next` gives the number of the first line that has the name, or None.
    at = next((number for number, line in numbered if _name_on(line) == name), None)
    if at is None:
        lines.append(f"{name} = {value}")
    else:
        lines[at - 1] = f"{name} = {value}"
    data_folder.mkdir(parents=True, exist_ok=True)
    _write_whole(file, "".join(f"{line}\n" for line in lines))

    # Shown with its unit; the file, just written, holds the value alone.
    told = [f"{name} = {as_shown(name, value)}"]
    if name == "library_folder":
        told += [
            f"{FOR_COPIES_MADE_FROM_NOW_ON} Nothing was moved or copied.",
            "Markdown copies already in that folder are taken in at the next run.",
        ]
    else:
        told.append(FOR_COPIES_MADE_FROM_NOW_ON)
    return "\n".join(told)


# -- reading the file --------------------------------------------------------------


def _values_in_force(data_folder: Path) -> dict[str, str]:
    """The value of every setting as it is to be written, the file's where it has one, else the default."""
    file = settings_file(data_folder)
    in_the_file = _values_in_lines(file, _numbered(_lines_of(file)))
    return {setting.name: in_the_file.get(setting.name, setting.default) for setting in SETTINGS}


def _values_in_lines(file: Path, numbered: list[tuple[int, str]]) -> dict[str, str]:
    """The values the file's lines give, each as it is to be written. Stops at a line it cannot use."""
    values: dict[str, str] = {}
    on_line: dict[str, int] = {}
    for number, line in numbered:
        name, equals, typed = (part.strip() for part in line.partition("="))
        setting = _BY_NAME.get(name)
        if not equals or setting is None:
            raise _unreadable_line(file, number, line)
        if name in on_line:
            raise _unreadable_line(
                file,
                number,
                line,
                to_do=to(
                    "put it right",
                    f"keep one line of the two (the other is line {on_line[name]})",
                ),
            )
        on_line[name] = number
        # A setting with no default, the library folder, may be given as
        # nothing: it is then not set, which the commands that need it say.
        # Any other setting given as nothing is refused below, and never
        # quietly given its default.
        if not typed and not setting.default:
            continue
        value = setting.understood(typed)
        if value is None:
            raise _unreadable_line(
                file,
                number,
                line,
                to_do=to("put it right", f"correct that line; it can be: {setting.allowed}"),
            )
        values[name] = value
    return values


def _name_on(line: str) -> str:
    return line.partition("=")[0].strip()


def _numbered(lines: list[str]) -> list[tuple[int, str]]:
    """The lines that are not empty, each with its number counted from 1, without the spaces around it."""
    return [(number, line.strip()) for number, line in enumerate(lines, start=1) if line.strip()]


def _lines_of(file: Path) -> list[str]:
    """Every line of the settings file, as it is. No file yet means no lines."""
    if not file.exists():
        return []
    try:
        # "utf-8-sig" is UTF-8 that also accepts the invisible mark some
        # Windows programs put at the very start of a text file.
        text = file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        how_to_save_it = to("put it right", "save it in Notepad with the encoding UTF-8")
        raise SettingsFileUnreadable(
            "The settings file is not saved as UTF-8, so the tool cannot read it.\n"
            f"  {file}\n"
            f"  {how_to_save_it}",
            file=file,
            fault="not saved as UTF-8",
            to_do=how_to_save_it,
        ) from None
    return text.splitlines()


class SettingsFileUnreadable(Problem):
    """The settings file cannot be read. The message is what a command prints and stops with.

    `mdcopy doctor` prints the parts instead, in a few lines: the file, the
    fault in a few words, the line that is wrong as the message gives it
    (empty when the fault is not in one line), and what to do about it in
    one sentence.
    """

    def __init__(self, message: str, *, file: Path, fault: str, to_do: str, line: str = "") -> None:
        super().__init__(message)
        self.file = file
        self.fault = fault
        self.line = line
        self.to_do = to_do


def _unreadable_line(
    file: Path, number: int, line: str, to_do: str | None = None
) -> SettingsFileUnreadable:
    """A line of the settings file the tool cannot use, with what to do about it.

    Left out, what to do is what is said of a line that is no setting at all.
    """
    the_line = f"Line {number}: {line}"
    if to_do is None:
        to_do = to("put it right", "correct or delete that line (name = value)")
    return SettingsFileUnreadable(
        "The settings file has a line the tool cannot use.\n"
        f"  {file}\n"
        f"  {the_line}\n"
        f"  {to_do}",
        file=file,
        fault="a line cannot be used",
        line=the_line,
        to_do=to_do,
    )


def _write_whole(file: Path, text: str) -> None:
    """Write the settings file so that it is there whole or not at all (as `library._write_whole` does)."""
    unfinished = file.with_name(SETTINGS_FILE_NAME + ".unfinished")
    try:
        with unfinished.open("w", encoding="utf-8") as writing:
            writing.write(text)
            writing.flush()
            os.fsync(writing.fileno())
        os.replace(unfinished, file)
    except BaseException:
        unfinished.unlink(missing_ok=True)
        raise
