"""The engine seam: everything the rest of the tool knows about a PDF engine.

An engine is whatever reads the pages of a PDF. The tool never talks to Marker
or any other engine directly; it talks to this interface, so the engine can be
replaced without touching anything else. The tests put a stand-in engine here.

`Engine` is a Protocol: a description of the methods an engine must have. Any
object with these methods is an engine; nothing has to inherit from it. The
`...` in each method is where a real engine's own code would be.

`@dataclass(frozen=True)` makes a small record whose fields are listed below it
and cannot be changed once it is made.

Pages are physical pages, counted from 1 as a PDF viewer counts them.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal, Protocol, Sequence


@dataclass(frozen=True)
class GraphicsCard:
    """The graphics card an engine reads on: its name, and how much video memory it has."""

    name: str
    video_memory_gb: float | None  # None where the card has no memory of its own to speak of


@dataclass(frozen=True)
class EngineDescription:
    """What an engine says about itself.

    Each copy's metadata header records its name and version, and so does a
    kept page batch. The rest says whether the engine is ready to work on this
    computer: whether it is installed, whether its model files are there
    (None for an engine that has none), and the graphics card it sees, None
    where it sees none and reads on the processor alone. How it is to read is
    not here: that is told with every request (`ReadingSettings`).

    `mdcopy doctor` also reads the version the tool is made for
    (`pinned_version`, in the same form as `version`; empty for none), how
    much is fetched the first time when the model files are not there, and
    the folder they are fetched into.
    """

    name: str
    version: str
    installed: bool = True
    model_files_present: bool | None = None
    graphics_card: GraphicsCard | None = None
    pinned_version: str = ""
    first_download_gb: float | None = None
    model_files_folder: Path | None = None


# The two reading modes, by the user's names for them (8 December 2026).
# Forced OCR on, the default, reads every page from its image. In Balanced
# mode the engine decides page by page whether a page's words come from the
# PDF's own text or from the image.
FORCED_OCR_ON = "forced OCR on"
BALANCED_MODE = "balanced mode"
# The line that goes with Balanced mode's name wherever it is shown (the user,
# 8 December 2026, in place of SQ-39's).
BALANCED_MODE_EXPLAINED = (
    "The engine decides page by page. Where it judges the PDF's own text usable, the words come "
    "from that text; every other page is read from the image."
)


@dataclass(frozen=True)
class ReadingSettings:
    """How the engine is to read, for one run: the settings, or what `convert` was given for the run.

    Each changes what the engine gives back, so the engine is told them with
    every request to read pages, and a copy's header records them.
    """

    reading_mode: str = FORCED_OCR_ON
    mathematics_reading: bool = False  # formulas inside lines of text read as mathematics
    keep_pictures: bool = False  # each picture's image given back, not only its place
    low_video_memory: bool = False  # fewer pages read at once, for a small graphics card
    # The margins, in percent of the page: a block of text lying wholly inside
    # one is left out of the body (`in_a_margin`). At 0 this rule leaves
    # nothing out at that edge; running headers and footers are left out by
    # the engine's own labels, whatever the margins are.
    margin_sides: int = 0  # of the page's width, from its left edge and from its right
    margin_top: int = 0  # of the page's height, from its top edge
    margin_bottom: int = 0  # of the page's height, from its bottom edge


@dataclass(frozen=True)
class Box:
    """Where something stands on its page, as shares of the page's width and height.

    Measured from the page's top left corner: `top` 0.0 is the top edge and
    `bottom` 1.0 the bottom edge.
    """

    left: float
    top: float
    right: float
    bottom: float


def in_a_margin(box: Box, how: ReadingSettings) -> bool:
    """Whether something that stands at `box` lies wholly inside a margin of its page, as `how` sets them.

    The one test of it, for every engine, and one rule for all four edges:
    wholly inside, never partly, so that a line of the body that reaches
    into a margin stays.
    """
    sides, top, bottom = how.margin_sides / 100, how.margin_top / 100, how.margin_bottom / 100
    # A margin of nought holds nothing, not even a mark at the very edge.
    return (
        (sides > 0 and (box.right <= sides or box.left >= 1 - sides))
        or (top > 0 and box.bottom <= top)
        or (bottom > 0 and box.top >= 1 - bottom)
    )


@dataclass(frozen=True)
class RunningText:
    """The text of one running header or running footer on a page, and where it stands.

    `box` is None where the engine cannot say.
    """

    kind: Literal["header", "footer"]
    text: str
    box: Box | None = None


@dataclass(frozen=True)
class EdgeLine:
    """A short line at the very head or foot of a page that is not a running header or footer.

    The engine labelled it as text or a heading. It may be a running header
    all the same: the engine does not always know one when it sees one, and
    then the page's number is in this line. A footnote, a list, a table or a
    caption is never an edge line. Which lines count is the engine's to
    say; the measures are in the spec, section C.

    `in_body` says whether the line stands in the page's body too, or was
    left out of it (as text the engine took for repeated on page after
    page). `box` is None where the engine cannot say where it stands.
    """

    text: str
    box: Box | None = None
    in_body: bool = True


@dataclass(frozen=True)
class Picture:
    """A picture on a page: its number on the page, counted from 1, and its image if pictures were asked for.

    Its place is in the page's body, where the engine writes
    `place_of_a_picture(number)`, once. The words inside a picture are not
    read. `image` is the picture as an image file holds it, and `file_type`
    how the name of such a file ends ("jpeg", "png"); an engine gives an
    image only when it is told to keep pictures (`ReadingSettings`), and
    may give none where it cannot.
    """

    number: int
    image: bytes | None = None
    file_type: str = ""


# Around the words that stand at a picture's place in a body: a character of
# Unicode's private use area, which no page's text has.
_PICTURE_EDGE = chr(0xE001)


def place_of_a_picture(number: int) -> str:
    """What an engine writes in a page's body where picture `number` of the page stands."""
    return f"{_PICTURE_EDGE}picture {number}{_PICTURE_EDGE}"


# How a page's words were read: the two values of `PageResult.read_from`.
FROM_IMAGE = "image"
FROM_PDF_TEXT = "pdf text"
ReadFrom = Literal["image", "pdf text"]


@dataclass(frozen=True)
class PageResult:
    """What the engine returns for one page.

    `body` is the page's text as Markdown, with running headers and footers left
    out and with no page marker in it. The text of the running headers and
    footers comes separately, in `running_text`, and the page's edge lines in
    `edge_lines`. An edge line may stand in the body as well.

    `read_from` says how the page's words were read: from the page's picture
    (`FROM_IMAGE`) or from the PDF's own text (`FROM_PDF_TEXT`). `warnings`
    are what the engine has to say about the page, each a sentence written
    for the user that names the page; the copy's header carries them.

    `pictures` are the pictures on the page, in the order of their places in
    the body (see `Picture`).

    `margin_words` is how many words the engine left out of the body because
    their block of text lies wholly inside a margin of the page, as the
    reading settings set the margins (`in_a_margin`). Text the engine
    labelled a running header or footer is not counted.
    """

    physical_page: int
    body: str
    running_text: tuple[RunningText, ...] = ()
    edge_lines: tuple[EdgeLine, ...] = ()
    read_from: ReadFrom = FROM_IMAGE
    warnings: tuple[str, ...] = ()
    pictures: tuple[Picture, ...] = ()
    margin_words: int = 0


@dataclass(frozen=True)
class Progress:
    """One step forward in reading a PDF, as the engine reports it while it works.

    `doing` says in a few words what the engine is at; `done` of `of` says how
    far that has got. The command shows it as "reading pages: 12 of 251".
    """

    doing: str
    done: int
    of: int


# What to do when the computer's memory ran out, as every message that says it has it.
TO_FREE_MEMORY = "To free some: close other large programs"


class EngineFailure(Exception):
    """The engine could not do what it was asked with a PDF.

    Its message says why, in words written for the user: the final report of a
    run and `mdcopy status` show it as the reason the file failed. An engine
    raises this for what it can name, such as a file it cannot open. The run
    goes on with the next file.
    """


class EngineStopped(EngineFailure):
    """The engine was stopped before it had finished, because `stop` was called."""

    def __init__(self, message: str = "The engine was stopped before it had finished."):
        super().__init__(message)


class Engine(Protocol):
    def describe(self) -> EngineDescription:
        """The engine's name and version."""
        ...

    def load(self, report: Callable[[Progress], None]) -> None:
        """Make the engine ready to read, if it is not: start it, and load its models.

        The first time, that may mean fetching the model files. `report` is
        called at each step forward, as in `read_pages`. The 15-minute rule
        does not watch this: loading is not reading, and may take long.
        Raises EngineFailure if the engine cannot be made ready.
        """
        ...

    def page_count(self, pdf: Path) -> int:
        """How many physical pages the PDF has. Raises EngineFailure if it cannot say."""
        ...

    def read_pages(
        self,
        pdf: Path,
        physical_pages: Sequence[int],
        report: Callable[[Progress], None],
        how: ReadingSettings,
    ) -> list[PageResult]:
        """Read these physical pages and return one page result for each, in order.

        `how` says how to read them. `report` is a function the caller hands over. The engine calls it with
        a `Progress` each time it has taken a step, so that the caller can
        show that the work is alive.

        The engine must never return a page that was not asked for, leave out
        one that was (an empty page comes back with an empty body), write a page
        marker into a body, or supply a printed page number of its own. Each
        picture on a page leaves its place in the body, whether pictures are
        kept or not.

        Raises EngineFailure if it cannot read them, and EngineStopped if it
        was stopped.
        """
        ...

    def stop(self) -> None:
        """Stop reading at once. It may be called from another thread, while `read_pages` is at work.

        `read_pages` then raises EngineStopped. The engine can be asked to
        read again afterwards. The tool calls this when the engine has made
        no progress for too long (the 15-minute rule).
        """
        ...

    def close(self) -> None:
        """Let go of the engine: end its work and whatever it holds, its process included.

        The tool calls this when a run is over, however it ended, Ctrl+C
        included. The engine can be loaded again afterwards.
        """
        ...
