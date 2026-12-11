"""The commands: what the user types after `mdcopy`, and what the tool reports back.

`run` is the whole tool as a function. It is given the arguments, the engine,
the place to read the user's answers from and the places to print to, and it
gives back an exit code (0 means it worked). The tests call `run` with a
stand-in engine and with the answers a user would type; `main` is what the
real command calls.

`convert` gives back 0 only when everything that was chosen has its copy at the
end and every copy it was asked to make again was made again, or when the user
chose to convert nothing after all. It works in four steps: the selection
becomes a list of attachments; the list becomes a `Plan` (what will be
converted, for the first time or again; what is up to date; what cannot be
converted or failed before; and what is hand-edited and so not written over);
the plan is shown; and the plan is carried out one file at a time, whatever
happens to each, which gives an `Outcome` for the final report.

`convert`, `refresh` and `status` each begin by taking stock of the library
folder (see `adoption.py`): copies the catalogue has no note of are adopted.
`status` asks Zotero nothing and changes nothing in the library folder.

`refresh` reads the whole library from Zotero and brings the copies' headers,
the index and the flags up to date (see `in_step.py`). It converts nothing.

In `run` and `convert`, the lone `*` in the list of parameters means that every
parameter after it must be given by name, as in `run(argv, engine=...)`.

`today` is the day a copy is said to have been made on. Nobody gives it but the
tests, which need it to be the same day every time; left out, it is today.
"""

import argparse
import contextlib
import dataclasses
import datetime
import io
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence, TextIO

from mdcopy import (
    __version__,
    adoption,
    catalogue,
    doctor,
    in_step,
    library,
    marker_engine,
    page_batches,
    epub_channel,
    pdf_channel,
    run_display,
    stalls,
    wording,
)
from mdcopy.catalogue import Catalogue, Entry
from mdcopy.engine import Engine, EngineDescription, EngineFailure, Progress, ReadingSettings
from mdcopy.engine_process import EngineBroke, EngineInItsOwnProcess
from mdcopy.problems import Problem
from mdcopy.run_log import RunLog
from mdcopy.settings import (
    LIBRARY_FOLDER_NOT_SET,
    OFF,
    ON,
    NAMING_THE_LIBRARY_FOLDER,
    TO_CHOOSE_ANOTHER_FOLDER,
    TO_SET_THE_LIBRARY_FOLDER,
    as_shown,
    change_a_setting,
    listing_of_the_settings,
    one_setting_explained,
    read_settings,
    tool_data_folder,
)
from mdcopy.wording import copies as _copies
from mdcopy.wording import files as _files
from mdcopy.wording import to, what_to_do
from mdcopy.zotero import Attachment, Collection, ZoteroReader


def run(
    argv: Sequence[str],
    *,
    engine: Engine | None,
    environ: Mapping[str, str],
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    today: datetime.date | None = None,
    clock: stalls.Clock | None = None,
) -> int:
    # allow_abbrev=False: an option has to be typed in full. Otherwise argparse
    # would take "--e" for "--everything".
    parser = _Parser(
        prog="mdcopy",
        description="Keep a Markdown copy of each PDF and EPUB in a Zotero library.",
        allow_abbrev=False,
    )
    # Neither the command nor the way of choosing is made "required" here:
    # argparse would answer their absence in its own words, and the tool
    # has an answer of its own for each, below.
    commands = parser.add_subparsers(dest="command", metavar="command")
    convert_command = commands.add_parser(
        "convert",
        help="convert the PDFs and EPUBs you choose: by citation key, collection, tag, or everything",
        description=(
            "Convert the PDFs and EPUBs you choose: by citation key, collection, tag, or "
            "everything."
        ),
        epilog=CONVERT_EXAMPLES,
        formatter_class=_ExamplesAsWritten,
        allow_abbrev=False,
    )
    # The ways of choosing can be given in any mix, each at most once but the
    # citation keys (the user, 11 December 2026). Giving none is answered
    # below, with the ways of choosing.
    convert_command.add_argument(
        "citation_key",
        nargs="*",  # none, one or more
        metavar="citation-key",
        help="one or more items, by citation key",
    )
    convert_command.add_argument(
        "--collection",
        metavar="NAME",
        help='a collection and the collections inside it, by name or path ("Coast / Signals")',
    )
    convert_command.add_argument(
        "--tag",
        metavar="TAG",
        help="everything that carries this tag, typed exactly as it is in Zotero",
    )
    convert_command.add_argument(
        "--everything",
        action="store_true",  # it takes no value: being there is the whole message
        help="every PDF and EPUB in Zotero",
    )
    convert_command.add_argument(
        "--yes",
        action="store_true",
        help="go on without asking",
    )
    convert_command.add_argument(
        "--retry-failures",
        action="store_true",
        help="also try again the files that failed or were skipped in an earlier run",
    )
    convert_command.add_argument(
        "--redo-stale",
        action="store_true",
        help="also convert again the Markdown copies whose file has changed in Zotero",
    )
    convert_command.add_argument(
        "--redo",
        action="store_true",
        help="convert again every Markdown copy in what you chose",
    )
    convert_command.add_argument(
        "--overwrite-hand-edited",
        action="store_true",
        help="with --redo or --redo-stale: also write over the Markdown copies edited by hand",
    )
    convert_command.add_argument(
        "--mathematics-reading",
        type=str.casefold,  # capital letters do not count: "On" is "on"
        choices=(OFF, ON),
        help="mathematics reading, for this run only",
    )
    convert_command.add_argument(
        "--keep-pictures",
        type=str.casefold,
        choices=(OFF, ON),
        help="keep pictures, for this run only",
    )

    commands.add_parser(
        "refresh",
        help=(
            "update the metadata of the Markdown copies from Zotero: titles, authors, tags, "
            "collections and flags. Nothing is converted"
        ),
        description=(
            "Read the whole library from Zotero and bring the metadata header of every "
            "Markdown copy, and the index, up to date with it. One whose file has changed in "
            "Zotero is flagged stale, and one that is no longer in Zotero is flagged "
            "orphaned. Nothing is converted, no file is renamed, and the text below a "
            "header is never touched. Zotero has to be open."
        ),
        allow_abbrev=False,
    )

    commands.add_parser(
        "status",
        help="count the files converted; list those failed or flagged, with the reasons",
        description=(
            "Show how many of the files chosen so far are converted, failed, skipped "
            "or not converted yet, and list the failed ones with their reasons. List "
            "the Markdown copies that are stale, orphaned or hand-edited, and say how many "
            "files in Zotero had no Markdown copy when mdcopy refresh last read it. Zotero does "
            "not have to be open."
        ),
        allow_abbrev=False,
    )

    commands.add_parser(
        "doctor",
        help="check Zotero, the engine, the graphics card, memory and disk, and say what to do",
        description=(
            "Check, and explain in plain words: whether Zotero is running with its local "
            "service switched on; whether the engine is installed at the version the tool "
            "is made for, with its model files; whether a graphics card is seen; whether the "
            "library folder is set and can be written to; whether the settings file can be "
            "read; and whether there is enough free memory and disk space for a long run. "
            "Nothing is changed."
        ),
        allow_abbrev=False,
    )

    settings_command = commands.add_parser(
        "settings",
        help="show the settings, or change one: mdcopy settings <name> <value>",
        description=(
            "With nothing after it, list the settings and their values. With a name, show "
            "what that setting does. With a name and a value, change that one setting. The "
            "settings are for Markdown copies made from now on: those already made stay as they are. "
            "Zotero does not have to be open. A value with spaces goes in quotation marks, "
            'as in: mdcopy settings reading_mode "balanced mode" (the other reading mode, '
            'the default, is "forced OCR on").'
        ),
        allow_abbrev=False,
    )
    settings_command.add_argument("name", nargs="?", help="the setting to show or change")
    settings_command.add_argument("value", nargs="?", help="its new value")

    # argparse prints its help and its complaints by itself and then stops the
    # whole program by raising SystemExit. The two `redirect` lines send what it
    # prints to the places this function was given, and catching SystemExit
    # turns the stop into an ordinary exit code.
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            # What argparse does not know is handed back, so that the command
            # it was typed after can answer for it, and name its own help.
            arguments, not_known = parser.parse_known_args(argv)
            if arguments.command is None:
                parser.exit(_TYPED_WRONGLY, THE_COMMANDS + "\n")
            if not_known:
                commands.choices[arguments.command].error(
                    "unrecognized arguments: " + " ".join(not_known)
                )
            if arguments.command == "convert" and not (
                arguments.everything
                or arguments.collection is not None
                or arguments.tag is not None
                or arguments.citation_key
            ):
                convert_command.exit(_TYPED_WRONGLY, WAYS_OF_CHOOSING + "\n")
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 1

    try:
        if arguments.command == "status":
            return status(environ=environ, stdout=stdout)
        if arguments.command == "refresh":
            return refresh(environ=environ, stdout=stdout, today=today or datetime.date.today())
        if arguments.command == "settings":
            return show_or_change_settings(
                arguments.name, arguments.value, environ=environ, stdout=stdout
            )
        if arguments.command == "doctor":
            return doctor.doctor(engine=engine, environ=environ, stdout=stdout)

        # What is left is `convert`, with at least one way of choosing:
        # none was refused above.
        return convert(
            Selection(
                citation_keys=tuple(arguments.citation_key),
                collection=arguments.collection,
                tag=arguments.tag,
                everything=arguments.everything,
            ),
            Options(
                retry_failures=arguments.retry_failures,
                redo_stale=arguments.redo_stale,
                redo=arguments.redo,
                overwrite_hand_edited=arguments.overwrite_hand_edited,
                # None where the option was not given: the setting holds.
                mathematics_reading=_true_unless_off(arguments.mathematics_reading),
                keep_pictures=_true_unless_off(arguments.keep_pictures),
                yes=arguments.yes,
            ),
            engine=engine,
            environ=environ,
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            today=today or datetime.date.today(),
            clock=clock or stalls.SystemClock(),
        )
    except Problem as problem:
        print(problem, file=stderr)
        return 1
    except KeyboardInterrupt:
        # Ctrl+C before a run had begun: while Zotero was being read, or at a
        # question. Nothing was under way that needs more than a word.
        print("\nStopped.", file=stderr)
        return 1


# The exit code argparse itself gives a command that was typed wrongly.
_TYPED_WRONGLY = 2


class _Parser(argparse.ArgumentParser):
    """argparse, answering a slip in typing in two lines.

    argparse answers one with a block that lists every option in square
    brackets ("usage:"), and then its sentence. Here the sentence stands
    alone, with where every option is explained. (The likeliest slips of a
    new user get an answer of the tool's own, in `run`: `mdcopy convert`
    with nothing after it is told the four ways of choosing, and `mdcopy`
    alone is told the five commands.) Each still ends as a failure, with
    argparse's own exit code.
    """

    def error(self, message: str):
        where = what_to_do("see every option", f"{self.prog} --help")
        self.exit(_TYPED_WRONGLY, f"{self.prog}: {message}\n{where}\n")


class _ExamplesAsWritten(argparse.HelpFormatter):
    """argparse's help, but a text of several lines (the examples) keeps its lines as written.

    A text of one line, the description, is broken to fit the window as usual.
    """

    def _fill_text(self, text, width, indent):
        if "\n" in text:
            return "".join(indent + line for line in text.splitlines(keepends=True))
        return super()._fill_text(text, width, indent)


# The examples under `mdcopy convert --help` (the user, 11 December 2026).
CONVERT_EXAMPLES = (
    "examples:\n"
    "  mdcopy convert marlowe1987\n"
    "  mdcopy convert marlowe1987 nettle1999\n"
    '  mdcopy convert --collection "Coast / Signals"\n'
    '  mdcopy convert marlowe1987 --tag "to read"\n'
    '  mdcopy convert --collection "Coast / Signals" --tag "to read"\n'
    "    converts both in one run\n"
    "    an item in both is converted once"
)

# What `mdcopy convert` with nothing after it is told (the user, 11 December 2026).
WAYS_OF_CHOOSING = (
    "Say what to convert:\n"
    "  mdcopy convert <citation-key>\n"
    '  mdcopy convert --collection "<name>"\n'
    '  mdcopy convert --tag "<tag>"\n'
    "  mdcopy convert --everything\n"
    '  mdcopy convert <citation-key> --collection "<name>" --tag "<tag>"\n'
    "    converts all of these in one run\n"
    "    an item chosen twice is converted once\n"
    + what_to_do("see every option", "mdcopy convert --help")
)


# What `mdcopy` alone is told: each command in a few words. `mdcopy --help`
# says more of each.
THE_COMMANDS = (
    "Say what to do, with one of five commands:\n"
    "  mdcopy convert    make a Markdown copy of each PDF and EPUB you choose\n"
    "  mdcopy refresh    update the metadata of the Markdown copies from Zotero\n"
    "  mdcopy status     count the files converted; list those failed or flagged\n"
    "  mdcopy doctor     check Zotero, the engine, the graphics card, memory and disk\n"
    "  mdcopy settings   show the settings, or change one\n"
    + what_to_do("see more", "mdcopy --help")
)


class _InParts(io.TextIOBase):
    """What a command prints, with an empty line between its parts.

    It passes on everything printed to it. `new_part` puts an empty line
    before what comes next, unless nothing has been printed yet or an empty
    line is there already.
    """

    def __init__(self, stream: TextIO):
        self._stream = stream
        self._end = "\n\n"  # the last two characters printed; at the start, as after an empty line

    def write(self, text: str) -> int:
        self._stream.write(text)
        self._end = (self._end + text)[-2:]
        return len(text)

    def flush(self) -> None:
        self._stream.flush()

    def the_user_pressed_enter(self) -> None:
        """After a question: Enter ended its line in the window, though nothing was printed."""
        self._end = "?\n"

    def new_part(self) -> None:
        if self._end != "\n\n":
            self.write("\n" if self._end.endswith("\n") else "\n\n")


@dataclass(frozen=True)
class Selection:
    """What the user chose to convert: any mix of citation keys, a collection, a tag and everything."""

    citation_keys: tuple[str, ...] = ()
    collection: str | None = None  # its name or path, as typed
    tag: str | None = None
    everything: bool = False

    @property
    def in_words(self) -> str:
        """What was chosen, for the log: 'citation keys "a", "b", collection "To read"'."""
        parts = []
        if self.citation_keys:
            keys = ", ".join(f'"{key}"' for key in self.citation_keys)
            parts.append(f"citation key {keys}" if len(self.citation_keys) == 1 else f"citation keys {keys}")
        if self.collection is not None:
            parts.append(f'collection "{self.collection}"')
        if self.tag is not None:
            parts.append(f'tag "{self.tag}"')
        if self.everything:
            parts.append("everything")
        return ", ".join(parts)


@dataclass(frozen=True)
class Options:
    """What the user asked of this one run of `convert`, beyond what to convert."""

    retry_failures: bool = False  # try again the files that failed in an earlier run
    redo_stale: bool = False  # convert again the copies whose source file has changed
    redo: bool = False  # convert again every copy in the selection
    overwrite_hand_edited: bool = False  # and do so even where a copy was edited by hand
    # A value for this run in place of the setting; None leaves the setting.
    mathematics_reading: bool | None = None
    keep_pictures: bool | None = None
    yes: bool = False  # go on without the question before the run

    @property
    def in_words(self) -> str:
        """The options that were given, for the log. Empty if none was."""
        asked = [
            words
            for given, words in (
                (self.retry_failures, "retry failures"),
                (self.redo_stale, "convert the stale Markdown copies again"),
                (self.redo, "convert every Markdown copy again"),
                (self.overwrite_hand_edited, "overwrite hand-edited Markdown copies"),
                (
                    self.mathematics_reading is not None,
                    f"mathematics reading {ON if self.mathematics_reading else OFF} for this run",
                ),
                (
                    self.keep_pictures is not None,
                    f"keep pictures {ON if self.keep_pictures else OFF} for this run",
                ),
                (self.yes, "go on without the question"),
            )
            if given
        ]
        return "".join(f", and {words}" for words in asked)


def _true_unless_off(typed: str | None) -> bool | None:
    """An option's value as typed ("on" is true, "off" false); None if it was not given."""
    return None if typed is None else typed != OFF


def _this_run_or_the_setting(for_this_run: bool | None, setting: bool) -> bool:
    """The value given for this run where there is one, else the setting."""
    return setting if for_this_run is None else for_this_run


# What to say when a way of choosing was given with nothing typed for it.
HOW_TO_GIVE = {
    "citation key": "No citation key was given.\n  "
    + to("convert one item", "mdcopy convert <citation-key>"),
    "collection": "No collection's name was given.\n  "
    + to("convert a collection", 'mdcopy convert --collection "<name>"'),
    "tag": "No tag was given.\n  "
    + to("convert everything that carries a tag", 'mdcopy convert --tag "<tag>"'),
}


def convert(
    selection: Selection,
    options: Options,
    *,
    engine: Engine | None,
    environ: Mapping[str, str],
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    today: datetime.date,
    clock: stalls.Clock,
) -> int:
    # The spaces around what was typed do not count, and nothing typed is
    # refused. A key typed twice counts once.
    keys = tuple(key.strip() for key in selection.citation_keys)
    selection = Selection(
        citation_keys=tuple(dict.fromkeys(keys)),
        collection=None if selection.collection is None else selection.collection.strip(),
        tag=None if selection.tag is None else selection.tag.strip(),
        everything=selection.everything,
    )
    for way, typed in (
        *(("citation key", key) for key in keys),
        ("collection", selection.collection),
        ("tag", selection.tag),
    ):
        if typed == "":
            raise Problem(HOW_TO_GIVE[way])

    data_folder = tool_data_folder(environ)
    # From here on, everything the command prints goes into the log of this
    # run as well.
    log = RunLog(data_folder)
    log.write(f"mdcopy {__version__}: convert, {selection.in_words}{options.in_words}")
    stdout_logged = log.also(stdout)
    in_parts = _InParts(stdout_logged)
    try:
        return _convert(
            selection,
            options,
            engine=engine,
            data_folder=data_folder,
            log=log,
            # A question can be put only to someone who sees it and can
            # answer: what is printed goes to a terminal window, and what
            # is typed comes from one.
            can_ask=_is_a_terminal_window(stdin) and _is_a_terminal_window(stdout),
            stdin=stdin,
            stdout=in_parts,
            stderr=log.also(stderr),
            today=today,
            clock=clock,
            display=run_display.for_the_run(stdout, stdout_logged, log, clock),
        )
    except Problem as problem:
        # `run` prints the message for the user, which stands apart from
        # what was printed before it; the log keeps it too.
        in_parts.new_part()
        log.write(f"Stopped: {problem}")
        raise
    finally:
        # However the run ended, Ctrl+C included, the engine's process is
        # ended with it, so that none is left running.
        if engine is not None:
            engine.close()


def _described(engine: Engine, log: RunLog) -> EngineDescription:
    """The engine's description, or a `Problem` in plain words if it cannot start.

    This is the first time a run asks the engine anything, and the real one
    starts its own process to answer. If that breaks, the user is pointed to
    `mdcopy doctor`; Python's own report of the error goes into the log.
    """
    try:
        return engine.describe()
    except (EngineFailure, EngineBroke) as error:
        log.write(traceback.format_exc())
        raise Problem(
            "The engine could not start. Nothing was converted.\n  "
            + to("see what is wrong", "mdcopy doctor")
        ) from error


def _convert(
    selection: Selection,
    options: Options,
    *,
    engine: Engine | None,
    data_folder: Path,
    log: RunLog,
    can_ask: bool,
    stdin: TextIO,
    stdout: _InParts,
    stderr: TextIO,
    today: datetime.date,
    clock: stalls.Clock,
    display: run_display.RunDisplay,
) -> int:
    settings = read_settings(data_folder)
    library_folder = _library_folder_set(settings.library_folder)
    # `closing` lets go of the catalogue's file when the block below is left,
    # however it is left. The catalogue is opened before Zotero is asked, so
    # that one the tool cannot read stops the command at once.
    with contextlib.closing(Catalogue(data_folder)) as the_catalogue:
        _take_stock_before_writing(the_catalogue, library_folder, stdout=stdout)

        zotero = ZoteroReader(settings.zotero_address)
        attachments = _attachments_chosen(selection, zotero, stdin=stdin, stdout=stdout)
        if attachments is None:
            print("Nothing was converted.", file=stdout)
            return 0

        known = the_catalogue.entries()
        plan = _plan(attachments, library_folder, known=known, options=options)
        # How the engine is to read: the settings, with a value given for
        # this run alone in its place.
        reading = ReadingSettings(
            reading_mode=settings.reading_mode,
            mathematics_reading=_this_run_or_the_setting(
                options.mathematics_reading, settings.mathematics_reading
            ),
            keep_pictures=_this_run_or_the_setting(options.keep_pictures, settings.keep_pictures),
            low_video_memory=settings.low_video_memory,
            margin_sides=settings.margin_sides,
            margin_top=settings.margin_top,
            margin_bottom=settings.margin_bottom,
        )
        # Only a PDF needs the engine; an EPUB is read without it. So a run
        # with no PDF to convert goes ahead when the engine is not installed.
        pdfs_to_convert = [one for one in plan.to_convert if one.attachment.format == "pdf"]

        # Where nothing will be converted, the final report says it all, once,
        # and there is nothing to ask about.
        if plan.to_convert:
            stdout.new_part()
            _say_what_will_be_done(plan, stdout=stdout)
            if pdfs_to_convert and engine is None:
                raise Problem(
                    "The engine is not installed. Nothing was converted.\n"
                    + "\n".join(f"  {line}" for line in doctor.RUN_THE_INSTALL_AGAIN)
                )
            # A setting is written into every copy the run makes, and a copy
            # is not made again when a setting changes: so the settings are
            # shown, and the run waits for a yes (spec SQ-47).
            stdout.new_part()
            _say_how_the_copies_will_be_made(
                library_folder,
                _settings_for_this_run(
                    reading, settings.page_batch_size, options, a_pdf=bool(pdfs_to_convert)
                ),
                stdout=stdout,
            )
            # Everything can be days of work, so it is never started by a
            # slip of the hand: Enter alone then means no.
            everything = selection.everything
            go_on = options.yes or _the_user_says_yes(
                f"That is everything in Zotero: {_files(len(plan.to_convert))} to convert."
                if everything
                else "",
                GO_ON,
                enter_means_yes=not everything,
                can_ask=can_ask,
                stdin=stdin,
                stdout=stdout,
            )
            if go_on is not True:
                print("Nothing was converted.", file=stdout)
                if go_on is False:
                    # Answered no: the settings, as `mdcopy settings` shows
                    # them, for one to be changed before the next try (the
                    # user, 11 December 2026).
                    stdout.new_part()
                    print(listing_of_the_settings(data_folder), file=stdout)
                return 0

        # The engine is asked only now, as it takes a moment: the real engine
        # starts its own process to answer (6 seconds at its first start of
        # the day on the reference machine, 2 after it). That is too long a
        # silence between the list and the question above, so the question
        # of a computer without a graphics card is one of its own, after it.
        if pdfs_to_convert and _described(engine, log).graphics_card is None:
            if options.yes:
                # Nobody is asked, but the run's log says why it was slow.
                stdout.new_part()
                print(marker_engine.WITHOUT_A_GRAPHICS_CARD, file=stdout)
            elif _the_user_says_yes(
                marker_engine.WITHOUT_A_GRAPHICS_CARD,
                GO_ON_WITHOUT_A_GRAPHICS_CARD,
                enter_means_yes=False,
                can_ask=can_ask,
                stdin=stdin,
                stdout=stdout,
            ) is not True:
                print("Nothing was converted.", file=stdout)
                return 0

        outcome = _carry_out(
            plan,
            known,
            Run(
                library_folder=library_folder,
                engine=engine,
                catalogue=the_catalogue,
                log=log,
                today=today,
                reading=reading,
                page_batch_size=settings.page_batch_size,
                minutes_before_a_skip=settings.minutes_before_a_skip,
                clock=clock,
                overwrite_hand_edited=options.overwrite_hand_edited,
                stdout=stdout,
                stderr=stderr,
                display=display,
            ),
        )

    _say_what_was_done(outcome, plan, log=log, stdout=stdout)
    # The command has succeeded only when everything chosen has its copy, and
    # every copy it was asked to make again was made again.
    not_done = (
        plan.cannot_be_converted
        or plan.failed_before
        or plan.skipped_before
        or plan.hand_edited
        or outcome.failed
        or outcome.skipped
        or outcome.not_reached
    )
    return 1 if not_done else 0


# -- what was chosen -------------------------------------------------------------


def _attachments_chosen(
    selection: Selection, zotero: ZoteroReader, *, stdin: TextIO, stdout: _InParts
) -> list[Attachment] | None:
    """The attachments the selection stands for, each once. None means that the user chose nothing after all.

    The citation keys are looked up first. A key that no item has, or whose
    item has no PDF or EPUB, is named, each on a line of its own, and the run
    stops there, before any other question (the user, 11 December 2026).
    """
    chosen: list[Attachment] = []
    not_there = []
    for key in selection.citation_keys:
        item = zotero.item_with_citation_key(key)
        if item is None:
            not_there.append(f'No item in Zotero has the citation key "{key}".')
            continue
        attachments = zotero.attachments_of(item)
        if not attachments:
            not_there.append(f'The item "{key}" has no PDF or EPUB file.')
        chosen += attachments
    if not_there:
        raise Problem("\n".join([*not_there, "Nothing was converted."]))

    if selection.collection is not None:
        collection = _collection_chosen(selection.collection, zotero, stdin=stdin, stdout=stdout)
        if collection is None:
            return None
        attachments = zotero.attachments_in(collection)
        if not attachments:
            raise Problem(f'The collection "{collection.path}" holds no PDF or EPUB file.')
        chosen += attachments

    if selection.tag is not None:
        attachments = zotero.attachments_with_tag(selection.tag)
        if not attachments:
            raise Problem(
                f'Nothing with a PDF or EPUB in Zotero carries the tag "{selection.tag}".\n'
                "  A tag is typed exactly as it is in Zotero, capital letters included."
            )
        chosen += attachments

    if selection.everything:
        print(READING_THE_WHOLE_LIBRARY, file=stdout, flush=True)
        attachments = zotero.every_attachment()
        if not attachments:
            raise Problem("Zotero has no PDF or EPUB file.")
        chosen += attachments

    # A file chosen in two ways is converted once.
    return list({attachment.key: attachment for attachment in chosen}.values())


# Zotero took 33 seconds over a library of 13,000 entries. Without a word the
# command would seem to have stopped.
READING_THE_WHOLE_LIBRARY = f"Reading the whole library from Zotero. {wording.ABOUT_A_MINUTE}"


def _collection_chosen(
    name: str, zotero: ZoteroReader, *, stdin: TextIO, stdout: _InParts
) -> Collection | None:
    """The one collection the user means by this name. None means that none was chosen.

    A name can occur more than once in Zotero, under different collections.
    Then the matches are shown with their paths and the user is asked which.
    """
    named = zotero.collections_called(name)
    if not named:
        raise Problem(f'No collection in Zotero is called "{name}".')
    if len(named) == 1:
        return named[0]

    stdout.new_part()
    print(f'{len(named)} collections are called "{name}":', file=stdout)
    for number, collection in enumerate(named, start=1):
        print(f"  {number}  {collection.path}", file=stdout)
    # A path says which one is meant only for a collection that sits inside
    # another. One at the top has a path that is its bare name, which is the
    # very thing that occurs more than once; it can be chosen here, by number.
    inside_another = [collection for collection in named if collection.path != collection.name]
    if inside_another:
        print(
            what_to_do(
                "skip this question next time",
                f'mdcopy convert --collection "{inside_another[0].path}"',
            ),
            file=stdout,
        )
    stdout.new_part()
    answer = _answer_to(
        wording.for_a_value("Which one, by its number?", "none"), stdin=stdin, stdout=stdout
    )
    # `isdecimal` is true only for a whole number written in digits, so a
    # word, an empty answer or "-1" never reaches `int`.
    if answer is not None and answer.isdecimal() and 1 <= int(answer) <= len(named):
        return named[int(answer) - 1]
    return None


# The two questions a run asks before it starts. They are worded apart, so
# that nobody takes the second for the first: Enter means yes at the first
# (unless everything was chosen), and no at the second.
GO_ON = "Go on?"
GO_ON_WITHOUT_A_GRAPHICS_CARD = "Go on without a graphics card?"


def _the_user_says_yes(
    what_to_know: str,
    question: str,
    *,
    enter_means_yes: bool,
    can_ask: bool,
    stdin: TextIO,
    stdout: _InParts,
) -> bool | None:
    """Ask whether to go on, after what the user should know first, if anything.

    True is yes and False is no. None means that nobody answered: the window
    was closed at the question. That is no yes either, whatever Enter means.
    An answer that is neither yes nor no is told so, and the question is put
    again: nothing is started on a guess (the user, 11 December 2026).

    Where it cannot be asked the command stops, and says how to run it
    without the question. It says no more than that: why a question cannot
    be put is plain to whoever sent what the command prints into a file
    (the user, 9 December 2026).
    """
    if not can_ask:
        raise Problem(THE_QUESTION_CANNOT_BE_ASKED)
    stdout.new_part()
    if what_to_know:
        print(what_to_know, file=stdout)
    while True:
        answer = _answer_to(
            wording.yes_or_no(question, enter_means_yes=enter_means_yes), stdin=stdin, stdout=stdout
        )
        if answer is None:
            return None
        meant = wording.answer_to_yes_or_no(answer, enter_means_yes=enter_means_yes)
        if meant is not None:
            return meant
        print(wording.ANSWER_Y_OR_N, file=stdout)


THE_QUESTION_CANNOT_BE_ASKED = "Nothing was converted.\n" + what_to_do(
    "go on", "run the same command with --yes"
)


def _is_a_terminal_window(stream: TextIO | None) -> bool:
    """Whether what is printed there is seen in a terminal window, or what is read is typed in one."""
    # A program started with no window at all has no stream; something that
    # is not a file may not have `isatty`.
    try:
        if stream is None or not stream.isatty():
            return False
    except (AttributeError, ValueError):
        return False
    if sys.platform != "win32":
        return True
    # On Windows, Python says yes for the null device as well, which is what
    # `mdcopy convert ... < NUL` reads from, and what a task that Windows
    # starts by itself may be given. Windows itself knows better: it can say
    # how a console is set up (GetConsoleMode), and of anything else it
    # cannot. ctypes is Python's way of calling a function of Windows' own.
    import ctypes
    import msvcrt

    try:
        handle = msvcrt.get_osfhandle(stream.fileno())
    except (AttributeError, OSError, ValueError):
        # Not a file of the operating system's: its own word stands.
        return True
    mode = ctypes.c_ulong()
    return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)))


def _answer_to(question: str, *, stdin: TextIO, stdout: _InParts) -> str | None:
    """Ask the user a question and give back what they typed, without the spaces around it.

    None means that nobody pressed Enter: there was nothing to read.
    """
    # end="" keeps the cursor on the question's line; flush=True makes the
    # question appear at once instead of waiting in Python's output buffer.
    print(question, end="", file=stdout, flush=True)
    answer = stdin.readline()
    if not answer.endswith("\n"):
        # The command was not run by a person at a keyboard, or the window
        # was closed. The next message still starts on a line of its own.
        print(file=stdout)
        return None
    stdout.the_user_pressed_enter()
    return answer.strip()


# -- what will be done with it ---------------------------------------------------


# Why the tool cannot convert a chosen attachment, as far as it can see before
# it starts. Seeing it costs nothing, so each run looks afresh.
ZOTERO_NAMES_NO_FILE = "Zotero names no file for it."
# The path follows, on a line of its own.
THE_FILE_IS_NOT_THERE = "The file is not where Zotero says it is:\n"


@dataclass(frozen=True)
class Planned:
    """One chosen attachment, with the file name its copy has or will be given."""

    attachment: Attachment
    copy_name: str
    reason: str = ""  # why it has not been converted, where that is the case
    again: bool = False  # whether it has a copy, which the run is to make again

    @property
    def label(self) -> str:
        """The copy's name without ".md": how an attachment that gets no copy is named."""
        return self.copy_name.removesuffix(".md")


@dataclass(frozen=True)
class Plan:
    """What a run will do with the attachments chosen, sorted out before it starts.

    Each chosen attachment is in exactly one of the lists, and each list is in
    the order of the copies' file names.
    """

    to_convert: list[Planned]  # for the first time, or again where that was asked
    up_to_date: list[Planned]  # the copy is in the library folder already
    cannot_be_converted: list[Planned]  # as the tool can see without trying
    failed_before: list[Planned]  # in an earlier run, and nobody asked to retry
    skipped_before: list[Planned]  # by the 15-minute rule in an earlier run, and nobody asked to retry
    # Copies the run was asked to make again and will not, because the user
    # has edited them and did not ask for them to be written over.
    hand_edited: list[Planned]

    @property
    def attachments(self) -> list[Planned]:
        """Everything that was chosen."""
        return (
            self.to_convert
            + self.up_to_date
            + self.cannot_be_converted
            + self.failed_before
            + self.skipped_before
            + self.hand_edited
        )


def _plan(
    attachments: list[Attachment],
    library_folder: Path,
    *,
    known: dict[str, Entry],
    options: Options,
) -> Plan:
    """Sort the chosen attachments. `known` is what the catalogue says of each, by its key."""
    names = library.names_of_the_copies(library_folder, attachments)
    # zip pairs each attachment with its name. `key=` tells `sorted` what to
    # sort by: here, the name alone.
    planned = sorted(
        (Planned(attachment, name) for attachment, name in zip(attachments, names)),
        key=lambda one: one.copy_name,
    )
    plan = Plan(
        to_convert=[],
        up_to_date=[],
        cannot_be_converted=[],
        failed_before=[],
        skipped_before=[],
        hand_edited=[],
    )
    for one in planned:
        file = one.attachment.file
        entry = known.get(one.attachment.key)
        # A copy is written whole or not at all, so one that is in the folder
        # is finished, whatever the catalogue knows of it. It is left alone
        # unless the user asked for copies to be made again.
        copy = library_folder / one.copy_name
        if copy.is_file():
            # The copy is read only when something was asked that depends on
            # what it says.
            read = library.read_copy(copy) if options.redo or options.redo_stale else None
            if read is None or not _asked_to_make_again(read, one.attachment, options):
                plan.up_to_date.append(one)
                continue
            # A copy the user has edited is never written over unasked,
            # whatever else was asked.
            if read.hand_edited and not options.overwrite_hand_edited:
                plan.hand_edited.append(_with_reason(one, read.hand_edited))
                continue
            # To be made again. From here on it is sorted like an attachment
            # that has no copy, since its file may be gone.
            one = dataclasses.replace(one, again=True)
        if file is None:
            plan.cannot_be_converted.append(_with_reason(one, ZOTERO_NAMES_NO_FILE))
        # Zotero names a place for a linked file even when the file has been
        # moved away, so the tool looks for itself.
        elif not file.is_file():
            plan.cannot_be_converted.append(_with_reason(one, f"{THE_FILE_IS_NOT_THERE}{file}"))
        elif _tried_again_only_on_request(entry) and not options.retry_failures:
            before = plan.skipped_before if entry.state == catalogue.SKIPPED else plan.failed_before
            before.append(_with_reason(one, entry.reason))
        else:
            plan.to_convert.append(one)
    return plan


def _tried_again_only_on_request(entry: Entry | None) -> bool:
    """Whether the attachment failed in the engine, or was skipped by the 15-minute rule, in an earlier run.

    Such a file is tried again only when the user asks.
    """
    return (
        entry is not None
        and entry.state in (catalogue.FAILED, catalogue.SKIPPED)
        and entry.retry_on_request
    )


def _asked_to_make_again(
    read: library.CopyRead, attachment: Attachment, options: Options
) -> bool:
    """Whether the user asked for this copy, as it was read, to be converted again."""
    if options.redo:
        return True
    # Otherwise only the stale copies were asked for. Whether this is one is
    # worked out here, from the copy's own record and what Zotero says now;
    # it does not wait for `refresh` to have written the flag. A copy whose
    # header cannot be read has no record to go by.
    return (
        options.redo_stale
        and read.fields is not None
        and in_step.is_stale(read.fields, attachment) is True
    )


def _with_reason(one: Planned, reason: str) -> Planned:
    # `replace` gives a copy of the record with this one field changed.
    return dataclasses.replace(one, reason=reason)


def _say_what_will_be_done(plan: Plan, *, stdout: TextIO) -> None:
    """The list before a run: what will be converted, by name, and what will not, counted.

    A file that will not be converted is named once, with its reason, in the
    final report (the user's choice of 9 December 2026, spec SQ-46).
    """
    # "Will convert", not "To convert": on screen only a line that says what
    # to do begins "To ...:" (the user, 9 December 2026).
    for again, heading in ((False, "Will convert"), (True, "Will convert again")):
        to_convert = [one for one in plan.to_convert if one.again == again]
        if to_convert:
            print(f"{heading}: {_files(len(to_convert))}", file=stdout)
        for one in to_convert:
            print(f"  {one.label}", file=stdout)
    for left, heading, counted in (
        # Not listed by name: for a whole library that is hundreds of lines
        # about files nothing will be done with.
        (plan.up_to_date, "Already converted", _files),
        (plan.hand_edited, HAND_EDITED_NOT_WRITTEN_OVER, _copies),
        (plan.cannot_be_converted, "Cannot be converted", _files),
        (plan.failed_before, "Failed in an earlier run, not tried again", _files),
        (plan.skipped_before, "Skipped in an earlier run, not tried again", _files),
    ):
        if left:
            print(f"{heading}: {counted(len(left))}", file=stdout)


HAND_EDITED_NOT_WRITTEN_OVER = "Hand-edited, not written over"


def _settings_for_this_run(
    reading: ReadingSettings, page_batch_size: int, options: Options, *, a_pdf: bool
) -> list[tuple[str, str]]:
    """The settings a run's copies are made with, each by its name and its value for this run.

    They are the settings a copy's header records, in the header's order. A
    value given for this run alone is marked. All but keep pictures say how
    a PDF is read: a run that converts e-books only is shown the one that
    holds for them.
    """

    def marked(value: str, for_this_run: bool | None) -> str:
        return value if for_this_run is None else f"{value} (this run only)"

    keep_pictures = (
        "keep_pictures",
        marked(ON if reading.keep_pictures else OFF, options.keep_pictures),
    )
    if not a_pdf:
        return [keep_pictures]
    return [
        ("reading_mode", reading.reading_mode),
        (
            "mathematics_reading",
            marked(ON if reading.mathematics_reading else OFF, options.mathematics_reading),
        ),
        keep_pictures,
        ("page_batch_size", str(page_batch_size)),
        ("low_video_memory", ON if reading.low_video_memory else OFF),
        # A margin is shown with its percent sign, as `mdcopy settings` shows it.
        *(
            (name, as_shown(name, str(percent)))
            for name, percent in (
                ("margin_sides", reading.margin_sides),
                ("margin_top", reading.margin_top),
                ("margin_bottom", reading.margin_bottom),
            )
        ),
    ]


def _say_how_the_copies_will_be_made(
    library_folder: Path, settings_for_this_run: list[tuple[str, str]], *, stdout: TextIO
) -> None:
    """Before the question: where the copies go, and the settings they are made with.

    A row for each setting, its name and its value in two columns, as
    `mdcopy settings` has them.
    """
    print(f"Library folder: {library_folder}", file=stdout)
    print("Settings for this run:", file=stdout)
    name_column = max(len(name) for name, _ in settings_for_this_run) + 3
    for name, value in settings_for_this_run:
        print(f"  {name:<{name_column}}{value}", file=stdout)


def _named_with_its_reason(one: Planned) -> str:
    """For a list of files that were not converted: what it is called, and under it why."""
    return "\n".join([f"  {one.label}", *wording.fitting(one.reason, "    ")])


def _in_a_line(reason: str) -> str:
    """A reason as it stands after "Failed:" while a run goes: its first line, what went wrong.

    What to do about it comes once, in the final report.
    """
    first = reason.splitlines()[0] if reason else ""
    if first.startswith(("The ", "Its ", "Something ")):
        first = first[0].lower() + first[1:]
    return first


# -- doing it ----------------------------------------------------------------------


@dataclass(frozen=True)
class Run:
    """What carrying out a plan needs, kept together so that it is handed on as one thing."""

    library_folder: Path
    engine: Engine
    catalogue: Catalogue
    log: RunLog
    today: datetime.date
    reading: ReadingSettings  # how the engine is to read, by the settings and this run's options
    page_batch_size: int  # how many pages of a PDF the engine is given at a time
    minutes_before_a_skip: int  # how long the engine may make no progress on a file
    clock: stalls.Clock  # what the time is read from
    overwrite_hand_edited: bool  # whether the user lifted the protection of hand-edited copies
    stdout: _InParts
    stderr: TextIO
    display: run_display.RunDisplay  # how each step the engine reports is shown


@dataclass(frozen=True)
class Outcome:
    """What a run did with the files its plan said to convert. Each list is in the order the run went."""

    converted: list[Planned]
    failed: list[Planned]  # each with its reason
    skipped: list[Planned]  # by the 15-minute rule, each with its reason
    not_reached: list[Planned]  # what was still to convert when the run was interrupted


def _carry_out(plan: Plan, known: dict[str, Entry], run: Run) -> Outcome:
    """Convert what the plan says to convert, one file after another, whatever happens to each.

    `known` is what the catalogue held of each attachment when the plan was made.
    """
    # Found out now, and not once for every file after the engine has spent
    # its time on it: a folder on a drive that is not plugged in, for example.
    try:
        run.library_folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise Problem(
            "The library folder is not there and cannot be made.\n"
            f"  {run.library_folder}\n"
            f"  {error}\n"
            f"  {TO_CHOOSE_ANOTHER_FOLDER}"
        ) from None
    # What a run that was killed while writing left in the folder is removed.
    library.clear_away_unfinished(run.library_folder)

    def failed_in_the_engine(one: Planned) -> bool:
        """Whether the file failed in the engine, or was skipped, in an earlier run."""
        return _tried_again_only_on_request(known.get(one.attachment.key))

    # The catalogue lists the attachments that have no copy. One whose copy
    # is to be made again has a copy, and keeps it whatever becomes of the
    # new attempt, so nothing is written down for it (`one.again`).
    for one in plan.cannot_be_converted:
        # A failure in the engine stays on record while the file is away, so
        # that the file is still not tried again unasked once it is back.
        if not one.again and not failed_in_the_engine(one):
            run.catalogue.record(_entry(one, catalogue.FAILED))
    for one in plan.to_convert:
        # A failure that is being tried again stays on record until the new
        # attempt is over; an interrupted run must not make it forgotten.
        if not one.again and not failed_in_the_engine(one):
            run.catalogue.record(_entry(one, catalogue.NOT_CONVERTED))

    outcome = Outcome(converted=[], failed=[], skipped=[], not_reached=list(plan.to_convert))
    # Ctrl+C reaches a Python program as a KeyboardInterrupt, raised wherever
    # the program happens to be. Catching it here ends the run in good order:
    # every file finished so far stays finished, and the report still comes.
    try:
        _convert_each(outcome, run)
    except KeyboardInterrupt:
        # Under the file it was at. The final report says what to do next.
        print("  Stopped.", file=run.stderr)
    return outcome


def _convert_each(outcome: Outcome, run: Run) -> None:
    """Convert what `outcome.not_reached` holds, moving each to where it ends up."""
    in_all = len(outcome.not_reached)
    run.stdout.new_part()
    while outcome.not_reached:
        one = outcome.not_reached[0]
        to_come = len(outcome.not_reached) - 1
        print(f"File {in_all - to_come} of {in_all}: {one.label}", file=run.stdout, flush=True)
        # `show` is handed to the engine, which calls it at each step forward.
        with run.display.file(in_all - to_come, in_all) as show:
            not_converted = _convert_one(one, run, show)
        # The file leaves `not_reached` last. If Ctrl+C lands in these few
        # lines, the report may then say too little, but never that a file
        # was dealt with when the catalogue does not know it.
        if not_converted is None:
            adoption.note_as_written(run.catalogue, run.library_folder / one.copy_name)
            outcome.converted.append(one)
            print("  Converted.", file=run.stdout, flush=True)
        else:
            state, reason = not_converted
            not_made = _with_reason(one, reason)
            # A copy that could not be made again is still there as it was.
            if not one.again:
                run.catalogue.record(_entry(not_made, state, retry_on_request=True))
            if state == catalogue.SKIPPED:
                outcome.skipped.append(not_made)
                print(f"  Skipped: {_in_a_line(reason)}", file=run.stderr, flush=True)
            else:
                outcome.failed.append(not_made)
                print(f"  Failed: {_in_a_line(reason)}", file=run.stderr, flush=True)
        outcome.not_reached.remove(one)


def _convert_one(
    one: Planned, run: Run, show: Callable[[Progress], None]
) -> tuple[catalogue.State, str] | None:
    """Convert one file and write its copy.

    Gives back None if that worked, or else whether it failed or was skipped,
    and the reason.
    """
    try:
        if one.attachment.format == "epub":
            _convert_an_epub(one, run)
            return None
        kept = page_batches.KeptBatches(
            run.catalogue,
            one.attachment.key,
            page_batches.made_from(
                library.fingerprint_of_the_source(one.attachment),
                run.engine.describe(),
                run.reading,
                run.page_batch_size,
            ),
        )
        # `_plan` put only attachments whose file is there under `to_convert`.
        converted = pdf_channel.read_pdf(
            run.engine,
            one.attachment.file,
            show,
            how=run.reading,
            batch_size=run.page_batch_size,
            kept=kept,
            minutes_before_a_skip=run.minutes_before_a_skip,
            clock=run.clock,
            keep_pictures_in=_where_pictures_are_kept(one, run),
        )
        library.write_copy(
            run.library_folder,
            one.attachment,
            converted,
            made_by=run.engine.describe(),
            read_with=run.reading,
            page_batch_size=run.page_batch_size,
            converted_on=run.today,
            over_a_hand_edited_copy=run.overwrite_hand_edited,
        )
        # The finished batches are kept until the copy is written, and no longer.
        kept.drop()
    except pdf_channel.Stalled as stalled:
        return catalogue.SKIPPED, str(stalled)
    except (EngineFailure, epub_channel.EpubUnreadable) as failure:
        return catalogue.FAILED, str(failure)
    except library.HandEdited:
        # The plan found the copy untouched, or not there at all; it was
        # edited, or arrived, while the run was going.
        return catalogue.FAILED, EDITED_DURING_THE_RUN
    # `Exception` is every error a program can meet. One file going wrong in a
    # way nobody foresaw must not cost the rest of a night's run: it is that
    # file's failure, and the run goes on. Python's own report of the error
    # (its "traceback") goes into the log, for whoever looks into it.
    except Exception as error:
        run.log.write(traceback.format_exc())
        return catalogue.FAILED, (
            "Something went wrong that the tool did not foresee.\n"
            f"{type(error).__name__}: {error}\n"
            "The log of this run has the details."
        )
    return None


def _convert_an_epub(one: Planned, run: Run) -> None:
    """Convert an EPUB and write its copy. The engine has no part in it."""
    library.write_copy(
        run.library_folder,
        one.attachment,
        epub_channel.read_epub(
            one.attachment.file,
            keep_pictures_in=_where_pictures_are_kept(one, run),
        ),
        made_by=None,
        read_with=run.reading,
        page_batch_size=run.page_batch_size,
        converted_on=run.today,
        over_a_hand_edited_copy=run.overwrite_hand_edited,
    )


def _where_pictures_are_kept(one: Planned, run: Run) -> str | None:
    """The name of the copy's subfolder, if the run keeps pictures; None if it leaves them out."""
    return library.pictures_folder_of(one.copy_name) if run.reading.keep_pictures else None


EDITED_DURING_THE_RUN = "Its Markdown copy was edited by hand during the run."


def _entry(one: Planned, state: catalogue.State, retry_on_request: bool = False) -> Entry:
    """What the catalogue is to hold of this attachment."""
    return Entry(
        attachment_key=one.attachment.key,
        label=one.label,
        state=state,
        reason=one.reason,
        retry_on_request=retry_on_request,
    )


def _say_what_was_done(outcome: Outcome, plan: Plan, *, log: RunLog, stdout: _InParts) -> None:
    """The final report.

    First every file that has no new copy, by name and with its reason, said
    here once. Then one sentence that counts, what to do next, and where
    the log is. (Where the copies are was shown before the run.) A count of
    nought is left out.
    """
    not_converted = (
        ("Failed", outcome.failed),
        ("Failed in an earlier run", plan.failed_before),
        ("Skipped", outcome.skipped),
        ("Skipped in an earlier run", plan.skipped_before),
        ("Cannot be converted", plan.cannot_be_converted),
    )
    if plan.hand_edited or any(those for _, those in not_converted):
        stdout.new_part()
    for heading, those in not_converted:
        if those:
            print(f"{heading}: {_files(len(those))}", file=stdout)
        for one in those:
            print(_named_with_its_reason(one), file=stdout)
    if plan.hand_edited:
        print(f"{HAND_EDITED_NOT_WRITTEN_OVER}: {_copies(len(plan.hand_edited))}", file=stdout)
        for one in plan.hand_edited:
            # The heading says that the body was changed; any other reason is given.
            said = one.reason == library.THE_BODY_WAS_CHANGED
            print(f"  {one.label}" if said else _named_with_its_reason(one), file=stdout)
        it = "it" if len(plan.hand_edited) == 1 else "them"
        print(
            what_to_do(f"write over {it}", "run the same command with --overwrite-hand-edited"),
            file=stdout,
        )
        print(f"  What you changed in {it} by hand is then lost.", file=stdout)

    failed = len(outcome.failed) + len(plan.failed_before)
    skipped = len(outcome.skipped) + len(plan.skipped_before)
    counted = ", ".join(
        f"{count:,} {what}"
        for count, what in (
            (len(outcome.converted), "converted"),
            (len(plan.up_to_date), "already converted"),
            (failed, "failed"),
            (skipped, "skipped"),
            (len(plan.cannot_be_converted), "cannot be converted"),
            (len(plan.hand_edited), "not written over"),
            (len(outcome.not_reached), "not reached"),
        )
        if count
    )
    stdout.new_part()
    # Every file chosen is in one of the counts, so there is always one to give.
    in_short = f"Stopped: {counted}." if outcome.not_reached else f"{counted}."
    # Broken to fit like any line: with counts in the thousands it can be long.
    print("\n".join(wording.fitting(in_short)), file=stdout)
    if outcome.not_reached:
        print(what_to_do("convert the rest", "run the same command again"), file=stdout)
    if failed or skipped:
        it = "it" if failed + skipped == 1 else "them"
        print(
            what_to_do(f"try {it} again", "run the same command with --retry-failures"),
            file=stdout,
        )
    if len(plan.up_to_date) == len(plan.attachments):
        it = "it" if len(plan.up_to_date) == 1 else "them"
        print(
            what_to_do(f"convert {it} again", "run the same command with --redo"),
            file=stdout,
        )
    print(f"Log: {log.file}", file=stdout)


# -- refresh -----------------------------------------------------------------------


def refresh(*, environ: Mapping[str, str], stdout: TextIO, today: datetime.date) -> int:
    """Bring the copies' headers, the index and the flags up to date with Zotero. Convert nothing."""
    stdout = _InParts(stdout)
    data_folder = tool_data_folder(environ)
    settings = read_settings(data_folder)
    library_folder = _library_folder_set(settings.library_folder)
    try:
        with contextlib.closing(Catalogue(data_folder)) as the_catalogue:
            _take_stock_before_writing(the_catalogue, library_folder, stdout=stdout)
            print(READING_THE_WHOLE_LIBRARY, file=stdout, flush=True)
            attachments = ZoteroReader(settings.zotero_address).every_attachment()
            outcome = in_step.bring_the_folder_into_step(
                the_catalogue, library_folder, attachments, today=today
            )
    except Problem:
        # `run` prints why it stopped, apart from what was printed before it.
        stdout.new_part()
        raise
    stdout.new_part()
    _say_what_refresh_did(outcome, stdout=stdout)
    return 0


def _say_what_refresh_did(outcome: in_step.Refreshed, *, stdout: _InParts) -> None:
    rewritten, left = len(outcome.rewritten), outcome.left_as_they_are
    if rewritten:
        print(f"Updated from Zotero: {_copies(rewritten)}", file=stdout)
    for one in outcome.rewritten:
        changed = [name for name in one.changed if name != "flags"]
        # What became of the flags is said in words: "flags (now stale; no longer orphaned)".
        flags = []
        if one.flags_gained:
            flags.append("now " + ", ".join(one.flags_gained))
        if one.flags_lost:
            flags.append("no longer " + ", ".join(one.flags_lost))
        if "flags" in one.changed:
            changed.append("flags" + (f" ({'; '.join(flags)})" if flags else ""))
        print(f"  {one.label}\n    Changed: {', '.join(changed)}", file=stdout)
    if left:
        print(f"Up to date with Zotero: {_copies(left)}", file=stdout)
    if outcome.not_readable:
        print(
            f"Header cannot be read, left alone: {_copies(len(outcome.not_readable))}",
            file=stdout,
        )
        for label in outcome.not_readable:
            print(f"  {label}", file=stdout)
    if not (rewritten or left or outcome.not_readable):
        print(NOTHING_IS_CONVERTED_YET, file=stdout)

    carrying = ", ".join(
        f"{outcome.flagged[flag]:,} {flag}" for flag in FLAGS_WORTH_A_LOOK if outcome.flagged[flag]
    )
    if carrying:
        if rewritten:
            stdout.new_part()
        print(f"Flagged now: {carrying}", file=stdout)
        print(what_to_do("list them", "mdcopy status"), file=stdout)
    if outcome.flagged[library.STALE]:
        print(
            what_to_do(
                "convert a stale one again", "mdcopy convert <citation-key> --redo-stale"
            ),
            file=stdout,
        )
    if outcome.without_a_copy:
        print(
            f"In Zotero with no Markdown copy yet: {_files(outcome.without_a_copy)}", file=stdout
        )


NOTHING_IS_CONVERTED_YET = "Nothing is converted yet."


# The flags that say something may be amiss with a copy. "parentless" is not
# among them: it says what the attachment is, and nothing is to be done about it.
FLAGS_WORTH_A_LOOK = (library.STALE, library.ORPHANED, library.HAND_EDITED, library.FILE_MISSING)


# -- taking stock, and status ------------------------------------------------------


def _library_folder_set(library_folder: Path | None) -> Path:
    """The library folder as it is set. A command that writes into it cannot go on without one."""
    if library_folder is None:
        raise Problem(f"{LIBRARY_FOLDER_NOT_SET}\n  {TO_SET_THE_LIBRARY_FOLDER}")
    return library_folder


def _take_stock_before_writing(
    the_catalogue: Catalogue, library_folder: Path, *, stdout: TextIO
) -> None:
    """Bring the catalogue and the index into line with the library folder, and say what was found.

    Copies the catalogue has no note of are adopted, and the index is put
    right. (No folder yet means no copies yet.) `convert` and `refresh` both
    begin so.
    """
    the_catalogue.turn_to(library_folder)
    if library_folder.is_dir():
        stock = adoption.take_stock(the_catalogue, library_folder, and_the_index=True)
        _say_what_stock_was_taken(stock, stdout=stdout)
    elif the_catalogue.copies():
        # The folder held copies and is not there: moved, or on a drive
        # that is not plugged in. Making it again and converting into it
        # would redo hours of work that is only out of sight.
        raise Problem(
            "The library folder is not there. The tool last saw "
            f"{_copies(len(the_catalogue.copies()))} in it.\n"
            f"  {library_folder}\n"
            f"  {to('put it right', 'put the folder back, or plug its drive in')}\n"
            f"  {to('use it in a new place', NAMING_THE_LIBRARY_FOLDER)}\n"
            f"  {to('start afresh', 'make the empty folder, then run the command again')}"
        )


def _say_what_stock_was_taken(stock: adoption.Stock, *, stdout: TextIO) -> None:
    """Say what the library folder held that the catalogue had no note of. Nothing, if nothing."""
    if stock.adopted:
        print(f"Taken in from the library folder: {_copies(len(stock.adopted))}", file=stdout)
    if stock.gone:
        print(
            f"Gone from the library folder: {_copies(len(stock.gone))} "
            "(made again when chosen for conversion)",
            file=stdout,
        )


def show_or_change_settings(
    name: str | None, value: str | None, *, environ: Mapping[str, str], stdout: TextIO
) -> int:
    """List the settings, explain one, or change one. Zotero is not asked, and no copy is touched."""
    data_folder = tool_data_folder(environ)
    if name is None:
        print(listing_of_the_settings(data_folder), file=stdout)
    elif value is None:
        print(one_setting_explained(data_folder, name), file=stdout)
    else:
        print(change_a_setting(data_folder, name, value), file=stdout)
    return 0


# -- status ------------------------------------------------------------------------


def status(*, environ: Mapping[str, str], stdout: TextIO) -> int:
    """Show where things stand. Zotero is not asked, and nothing in the library folder is changed."""
    stdout = _InParts(stdout)
    data_folder = tool_data_folder(environ)
    library_folder = read_settings(data_folder).library_folder
    with contextlib.closing(Catalogue(data_folder)) as the_catalogue:
        if library_folder is None:
            print(f"{LIBRARY_FOLDER_NOT_SET}\n{wording.IN}{TO_SET_THE_LIBRARY_FOLDER}", file=stdout)
        else:
            print(f"Library folder: {library_folder}", file=stdout)
            the_catalogue.turn_to(library_folder)
            if library_folder.is_dir():
                # `status` adopts what it finds but leaves the index to
                # `convert`: it may be asked while a run is going on, and two
                # commands must not write in the folder at once.
                stock = adoption.take_stock(the_catalogue, library_folder, and_the_index=False)
                _say_what_stock_was_taken(stock, stdout=stdout)
            elif the_catalogue.copies():
                # Not there now, as with a drive that is not plugged in. The
                # copies are not taken for gone.
                print(
                    "Not there now. What follows is what the tool last saw in it.", file=stdout
                )
        copies = list(the_catalogue.copies().values())
        without_a_copy = list(the_catalogue.entries().values())
        last_reading = the_catalogue.last_reading_of_zotero()

    stdout.new_part()
    if not copies and not without_a_copy:
        print(NOTHING_IS_CONVERTED_YET, file=stdout)
        print(what_to_do("convert one item", "mdcopy convert <citation-key>"), file=stdout)
        return 0

    # A count of nought is left out. Counted by attachment: two files that
    # carry the same key are one attachment's copy twice over. The braces
    # make a set, which holds each key once.
    converted = len({copy.attachment_key for copy in copies})
    if converted:
        print(f"Converted: {_files(converted)}", file=stdout)
    # A file with no reason is one a run chose and was stopped before it reached.
    not_reached = [
        entry for entry in without_a_copy
        if entry.state == catalogue.NOT_CONVERTED and not entry.reason
    ]  # fmt: skip
    # A file that failed in the engine is tried again only on request, and
    # the catalogue says so of it; any other failure is a file the tool
    # could not convert at all, as `convert` saw before it started.
    failed = [entry for entry in without_a_copy if entry.state == catalogue.FAILED]
    for heading, in_this_state in (
        ("Failed", [entry for entry in failed if entry.retry_on_request]),
        ("Skipped", [entry for entry in without_a_copy if entry.state == catalogue.SKIPPED]),
        ("Cannot be converted", [entry for entry in failed if not entry.retry_on_request]),
        (
            "Not converted",
            [
                entry for entry in without_a_copy
                if entry.state == catalogue.NOT_CONVERTED and entry.reason
            ],  # fmt: skip
        ),
    ):
        if in_this_state:
            print(f"{heading}: {_files(len(in_this_state))}", file=stdout)
        for entry in in_this_state:
            if entry.reason:
                print(
                    "\n".join([f"  {entry.label}", *wording.fitting(entry.reason, "    ")]),
                    file=stdout,
                )
    if any(entry.retry_on_request for entry in without_a_copy):
        print(
            what_to_do("try one again", "mdcopy convert <citation-key> --retry-failures"),
            file=stdout,
        )
    if not_reached:
        print(f"Chosen, not converted yet: {_files(len(not_reached))}", file=stdout)
        it = "it" if len(not_reached) == 1 else "them"
        print(
            what_to_do(f"convert {it}", "run mdcopy convert again, once no run is going"),
            file=stdout,
        )

    # The flags. A flag is not a state: a copy that carries one is among the
    # converted. Hand-edited is as the copy's body is now; the others are as
    # the copy's header says, which is as `refresh` last found them. Each is
    # said with what it means, for someone who meets the word here first.
    hand_edited = [copy for copy in copies if copy.hand_edited]
    flagged = [
        ("Stale (the file has changed in Zotero)", _carrying(library.STALE, copies)),
        # Not "the item is gone": a copy is also orphaned when only the
        # file was removed from Zotero and its item remains.
        ("Orphaned (no longer in Zotero)", _carrying(library.ORPHANED, copies)),
        ("Hand-edited (never written over unasked)", hand_edited),
        ("File missing (not where Zotero says it is)", _carrying(library.FILE_MISSING, copies)),
        # Not a flag but a warning, which the copy carries from its conversion
        # on. Not "was cut": inside a formula a loop is named and left.
        (
            "Runaway repetition (the engine repeated a phrase)",
            [copy for copy in copies if copy.runaway_repetition],
        ),
    ]
    if any(those for _, those in flagged):
        stdout.new_part()
        print("Of the Markdown copies:", file=stdout)
    for heading, those in flagged:
        if those:
            print(f"{heading}: {_copies(len(those))}", file=stdout)
        for copy in those:
            print(f"  {copy.label}", file=stdout)
            # The heading says that the body was changed; any other reason is given.
            if those is hand_edited and copy.hand_edited != library.THE_BODY_WAS_CHANGED:
                print(f"    {copy.hand_edited}", file=stdout)

    stdout.new_part()
    if last_reading is None:
        print("No mdcopy refresh recorded yet.", file=stdout)
        print(
            what_to_do("update the Markdown copies from Zotero", "mdcopy refresh"), file=stdout
        )
    elif last_reading.without_a_copy:
        print(
            f"Last mdcopy refresh: {last_reading.on.isoformat()}, when "
            f"{_files(last_reading.without_a_copy)} in Zotero had no Markdown copy.",
            file=stdout,
        )
    else:
        print(f"Last mdcopy refresh: {last_reading.on.isoformat()}.", file=stdout)
    return 0


def _carrying(flag: str, copies: list[catalogue.KnownCopy]) -> list[catalogue.KnownCopy]:
    """For `status`: the copies that carry this flag in their header."""
    return [copy for copy in copies if flag in copy.flags]


def main() -> int:
    # Output sent to a file or another program on Windows uses an older encoding
    # that cannot hold every letter. With errors="replace" such a letter in a
    # file name is printed as "?" where Python would otherwise stop with an
    # error of its own. (Python already does the like for error messages.)
    # No automated test reaches this: it needs a real conversion from a real
    # start of the command.
    sys.stdout.reconfigure(errors="replace")
    return run(
        sys.argv[1:],
        # The engine runs in a process of its own (`engine_process.py`).
        engine=(
            EngineInItsOwnProcess(marker_engine.MarkerEngine) if marker_engine.installed() else None
        ),
        environ=os.environ,
        stdin=sys.stdin,
        stdout=sys.stdout,
        stderr=sys.stderr,
    )
