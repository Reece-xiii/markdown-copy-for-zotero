"""A stand-in for the PDF engine, behind the engine seam.

It reads nothing. For each PDF it knows by file name, it hands back page results
that were written by hand, in the shape the real engine returns. It writes down
what it was asked, so a test can check that the tool asked for the right file.
As it hands back each page it reports a step forward: "reading pages", so many
of so many.

A test can tell it to go wrong over one PDF, by putting what should happen in
`will_raise` under the PDF's file name:

- `EngineFailure("...")`: the engine fails and says why;
- any other error, such as `RuntimeError("...")`: the engine breaks in a way
  nobody foresaw;
- `KeyboardInterrupt()`: the user presses Ctrl+C while this PDF is being read.
  That is how Python tells a program of an interruption.

`will_raise_on_page` does the same once the engine reaches one page of the
PDF, so that the pages before it are read: `(150, KeyboardInterrupt())`.

It can be told to make no progress: `will_stall_on_page` makes it stop at a
page and let time pass, minute by minute on the test's clock, until the tool
stops it; `minutes_per_page` makes it take so many minutes over each page, as
a slow engine that is still at work does. What it was stopped over, and after
how many minutes without progress, is written down in `stopped`.
`minutes_to_count_pages` makes it take so many minutes over counting a PDF's
pages, deaf to being stopped meanwhile.

Like the real engine it has to be loaded before it reads: at its first
request to read pages, unless the tool has had it loaded first, and again
after it was stopped. `minutes_to_load` makes loading take so many minutes,
as the real engine's does when it fetches its model files; `loads` counts
how often it was loaded.

A page result written with pictures gives each picture's image only when
the tool asked for pictures to be kept, as the real engine does.

A page may also be written as blocks of text with their places on the page
(`PageOfBlocks`), where a test is about where text stands. Its body is then
its blocks, each a paragraph.

Or it can be told to break the seam's rules: `returns_also_the_next_page`
makes it hand back, after the pages asked for, the page that follows them.
"""

import dataclasses
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from mdcopy.engine import (
    Box,
    EdgeLine,
    EngineDescription,
    EngineStopped,
    GraphicsCard,
    PageResult,
    Progress,
    ReadingSettings,
    RunningText,
    in_a_margin,
)
from tests.standins.clock import StandInClock


@dataclass(frozen=True)
class TextAt:
    """A block of text the engine finds on a page, a paragraph for instance, and where it stands."""

    text: str
    box: Box


@dataclass(frozen=True)
class PageOfBlocks:
    """A page written as the blocks of text the engine finds on it, in reading order, each with its place.

    The running headers and footers and the edge lines are given apart, as
    in a page result: they are not blocks of the body.
    """

    physical_page: int
    blocks: tuple[TextAt, ...]
    running_text: tuple[RunningText, ...] = ()
    edge_lines: tuple[EdgeLine, ...] = ()


@dataclass(frozen=True)
class Asked:
    """One request to read pages: which PDF, which physical pages, and how it was told to read them."""

    pdf: Path
    physical_pages: tuple[int, ...]
    how: ReadingSettings = ReadingSettings()  # left out, the seam's own defaults


class StandInEngine:
    def __init__(
        self, pages_by_pdf: dict[str, list[PageResult | PageOfBlocks]], clock: StandInClock
    ):
        """`pages_by_pdf` maps a PDF's file name to its hand-written pages, in page order.

        A page is a page result, or a `PageOfBlocks`.

        `clock` is the test's clock, on which time passes while it works.
        """
        self.pages_by_pdf = pages_by_pdf
        self.clock = clock
        self.asked: list[Asked] = []
        # What goes wrong when a PDF is read, by the PDF's file name.
        # BaseException is the family of everything Python can raise,
        # KeyboardInterrupt included.
        self.will_raise: dict[str, BaseException] = {}
        # What goes wrong when it reaches a page, by the PDF's file name.
        self.will_raise_on_page: dict[str, tuple[int, BaseException]] = {}
        # PDFs for which it gives back one page more than it was asked for.
        self.returns_also_the_next_page: set[str] = set()
        # The page at which it makes no more progress, by the PDF's file name.
        self.will_stall_on_page: dict[str, int] = {}
        # How many minutes it takes over each page, by the PDF's file name.
        self.minutes_per_page: dict[str, int] = {}
        # How many minutes it takes over counting a PDF's pages, by its file name.
        self.minutes_to_count_pages: dict[str, int] = {}
        # Each time it was stopped: the PDF's file name, and the minutes since
        # its last step forward.
        self.stopped: list[tuple[str, int]] = []
        # How many minutes loading takes, and how often it was loaded.
        self.minutes_to_load = 0
        # The graphics card it says it sees; None for none.
        self.graphics_card: GraphicsCard | None = GraphicsCard("stand-in card", 16.0)
        # What else it says of itself, for `mdcopy doctor`.
        self.version = "1"
        self.model_files_present = True
        self.first_download_gb = 1.0
        self.model_files_folder: Path | None = None
        self.closed = False  # whether it was let go of since it was last loaded
        self.loads = 0
        self._loaded = False
        self._stop_asked = False

    def describe(self) -> EngineDescription:
        return EngineDescription(
            name="stand-in engine",
            version=self.version,
            model_files_present=self.model_files_present,
            graphics_card=self.graphics_card,
            pinned_version="1",
            first_download_gb=self.first_download_gb,
            model_files_folder=self.model_files_folder,
        )

    def load(self, report: Callable[[Progress], None]) -> None:
        if not self._loaded:
            self._load("")

    def page_count(self, pdf: Path) -> int:
        self.clock.advance(60 * self.minutes_to_count_pages.get(Path(pdf).name, 0))
        return len(self.pages_by_pdf[Path(pdf).name])

    def read_pages(
        self,
        pdf: Path,
        physical_pages: Sequence[int],
        report: Callable[[Progress], None],
        how: ReadingSettings,
    ) -> list[PageResult]:
        self.asked.append(Asked(Path(pdf), tuple(physical_pages), how))
        self._stop_asked = False
        name = Path(pdf).name
        if not self._loaded:
            self._load(name)
        if name in self.will_raise:
            raise self.will_raise[name]
        by_page = {result.physical_page: result for result in self.pages_by_pdf[name]}
        results = []
        for page in physical_pages:
            if name in self.will_raise_on_page:
                raise_on, error = self.will_raise_on_page[name]
                if page == raise_on:
                    raise error
            if self.will_stall_on_page.get(name) == page:
                self._time_passes(name, minutes=24 * 60)
                raise RuntimeError("The stand-in engine made no progress for a day and was never stopped.")
            self._time_passes(name, minutes=self.minutes_per_page.get(name, 0))
            results.append(_as_told(by_page[page], how))
            report(Progress("reading pages", done=len(results), of=len(physical_pages)))
        if name in self.returns_also_the_next_page and physical_pages[-1] + 1 in by_page:
            results.append(by_page[physical_pages[-1] + 1])
        return results

    def stop(self) -> None:
        self._stop_asked = True
        # A stopped engine has to be loaded again, as the real one's process is started again.
        self._loaded = False

    @property
    def loaded(self) -> bool:
        """Whether it is loaded, and not stopped or let go of since: for the real engine, whether its process is running."""
        return self._loaded

    def close(self) -> None:
        self._loaded = False
        self.closed = True

    def _load(self, pdf_name: str) -> None:
        # Loaded afresh, it knows nothing of an earlier stop.
        self._stop_asked = False
        self._time_passes(pdf_name, minutes=self.minutes_to_load)
        self.loads += 1
        self._loaded = True
        self.closed = False

    def _time_passes(self, pdf_name: str, minutes: int) -> None:
        """Let so many minutes pass with no step forward, a minute at a time, unless the tool stops it first."""
        for minute in range(1, minutes + 1):
            self.clock.advance(60)
            if self._stop_asked:
                self.stopped.append((pdf_name, minute))
                raise EngineStopped()


def _as_told(result: PageResult | PageOfBlocks, how: ReadingSettings) -> PageResult:
    """The page's result, read `how` the tool said: with no picture's image unless pictures are to be kept."""
    if isinstance(result, PageOfBlocks):
        return _of_blocks(result, how)
    if how.keep_pictures or not result.pictures:
        return result
    # `replace` makes a copy of the record with these fields changed.
    return dataclasses.replace(
        result,
        pictures=tuple(dataclasses.replace(picture, image=None, file_type="") for picture in result.pictures),
    )


def _of_blocks(page: PageOfBlocks, how: ReadingSettings) -> PageResult:
    """The page result of a page written as blocks: each block a paragraph of its body.

    A block that lies wholly inside a margin is left out, as the real engine
    leaves it out, by the seam's own test of a box.
    """
    left_out = [block for block in page.blocks if in_a_margin(block.box, how)]
    in_the_body = [block for block in page.blocks if block not in left_out]
    return PageResult(
        physical_page=page.physical_page,
        body="\n\n".join(block.text for block in in_the_body),
        running_text=page.running_text,
        edge_lines=page.edge_lines,
        margin_words=sum(len(block.text.split()) for block in left_out),
    )
