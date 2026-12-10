"""The PDF channel: how one PDF is run through the engine, and what is then done to the engine's text.

A long PDF is sent to the engine in page batches, and the results are joined
so that every physical page appears exactly once, in order. Each finished
batch is kept until the copy is written, so that the next attempt at an
unfinished file goes on from the batch that was not finished.

If the engine makes no progress for 15 minutes (or as many as the settings
say), it is stopped and the file is skipped (see `stalls.py`).

What is done to the text is little, and the spec lists all of it (section C).
Each page gets its printed page number, where one can be trusted; its
runaway loops are cut after their first cycle; its noise is cleaned; its
note openers are written in one shape; and each picture's place becomes a
link to the picture or a comment where it was left out. Text lying in the
margins of a page is left out by the engine itself, which knows where a block
stands; the copy's warnings say how much, in one warning worded here
(`margin_text.py`).
"""

from pathlib import Path
from typing import Callable

from mdcopy import (
    margin_text,
    note_openers,
    noise_cleaning,
    pictures,
    printed_pages,
    runaway_loops,
    stalls,
)
from mdcopy.engine import Engine, EngineFailure, EngineStopped, PageResult, Progress, ReadingSettings
from mdcopy.library import Converted, Page
from mdcopy.page_batches import KeptBatches


def read_pdf(
    engine: Engine,
    pdf: Path,
    report: Callable[[Progress], None],
    *,
    how: ReadingSettings,
    batch_size: int,
    kept: KeptBatches,
    minutes_before_a_skip: int,
    clock: stalls.Clock,
    keep_pictures_in: str | None,
) -> Converted:
    """Have the engine read every physical page of the PDF, and give back the pages of its copy.

    `report` is called with each step forward the engine reports. The engine
    is told to read `how`, and is given `batch_size` pages at a time. A batch that `kept` holds from an
    earlier attempt is not read again; each batch the engine finishes is
    handed to `kept` at once.

    If the engine reports no step forward for `minutes_before_a_skip`
    minutes, by `clock`, it is stopped and `Stalled` is raised. The engine is
    loaded first, outside the watch: loading, which the first time includes
    fetching the model files, is not reading and may take long.

    Pictures are kept where `keep_pictures_in` names the copy's subfolder:
    linked into it, and handed to the writer to be saved there. None leaves
    them out.
    """
    engine.load(report)
    watch = stalls.Watch(engine.stop, minutes_before_a_skip * 60, clock)

    def report_and_watch(progress: Progress) -> None:
        watch.progress()
        report(progress)

    with watch:
        try:
            results = _every_page(engine, pdf, report_and_watch, how, batch_size, kept, watch)
        # Whatever the engine raised once it was stopped, the file was skipped.
        except Exception:
            if watch.stalled:
                raise Stalled(minutes_before_a_skip) from None
            raise
    return _copy_of(results, keep_pictures_in)


class Stalled(Exception):
    """The engine made no progress for the time allowed, and was stopped. The file is skipped.

    Its message is the reason, in words written for the user.
    """

    def __init__(self, minutes: int):
        super().__init__(f"The engine reported no progress for {minutes} minutes.")


def _every_page(
    engine: Engine,
    pdf: Path,
    report: Callable[[Progress], None],
    how: ReadingSettings,
    batch_size: int,
    kept: KeptBatches,
    watch: stalls.Watch,
) -> list[PageResult]:
    """The engine's page results for every page of the PDF, in order, batch by batch."""
    batches = cut_into_batches(engine.page_count(pdf), batch_size)
    # A kept batch is used only where it holds exactly the pages of a batch.
    kept_before = kept.finished()
    finished = {
        batch[0]: kept_before[batch[0]]
        for batch in batches
        if _pages_of(kept_before.get(batch[0], [])) == batch
    }
    if finished:
        report(Progress("page batches finished in an earlier run", len(finished), len(batches)))

    results: list[PageResult] = []
    for number, batch in enumerate(batches, start=1):
        if batch[0] in finished:
            results += finished[batch[0]]
            continue
        # The watch may have stopped the engine while it was not reading
        # pages: while it counted them, or between two batches. An engine
        # that was stopped then may not know it, so the tool looks itself.
        if watch.stalled:
            raise EngineStopped()
        read = engine.read_pages(pdf, batch, _in_its_batch(report, number, len(batches)), how)
        # The seam's rule: one result for each page asked for, in order, and
        # no other. A page given twice, or one too many where two batches
        # meet, would put its marker in the copy twice.
        if _pages_of(read) != batch:
            raise EngineFailure(OTHER_PAGES_THAN_ASKED_FOR)
        kept.keep(read)
        results += read
    return results


def _pages_of(results: list[PageResult]) -> list[int]:
    return [result.physical_page for result in results]


def _in_its_batch(
    report: Callable[[Progress], None], number: int, in_all: int
) -> Callable[[Progress], None]:
    """`report`, with each step said to be in batch `number` of `in_all`, where there is more than one."""
    if in_all == 1:
        return report

    def report_in_its_batch(progress: Progress) -> None:
        report(Progress(f"page batch {number} of {in_all}, {progress.doing}", progress.done, progress.of))

    return report_in_its_batch


OTHER_PAGES_THAN_ASKED_FOR = (
    "The engine gave back other pages than it was asked for, so no Markdown copy was written."
)


def cut_into_batches(page_count: int, batch_size: int) -> list[list[int]]:
    """The physical pages of a PDF, cut into batches of `batch_size` pages, the last one shorter.

    `range(1, n, size)` counts from 1 in steps of `size`: the first page of each batch.
    """
    return [
        list(range(first, min(first + batch_size, page_count + 1)))
        for first in range(1, page_count + 1, batch_size)
    ]


def _copy_of(results: list[PageResult], keep_pictures_in: str | None) -> Converted:
    """The pages of the copy, its warnings and its pictures, from the engine's page results for the whole PDF.

    `keep_pictures_in` is the copy's subfolder, if pictures are kept.
    """
    printed = printed_pages.trusted_numbers(results)
    # Loops are looked for in the engine's own text, and cut first.
    cut_pages = [runaway_loops.cut(result.physical_page, result.body) for result in results]
    cleaned_pages = [noise_cleaning.clean(text) for text, _ in cut_pages]
    pages = []
    kept_pictures: dict[str, bytes] = {}
    for result, cleaned_page in zip(results, cleaned_pages):
        # What stands at a picture's place is put in last, after every step on the engine's text.
        text, kept = pictures.put_in_place(
            result.physical_page,
            note_openers.rewrite(cleaned_page.text),
            result.pictures,
            keep_pictures_in,
        )
        kept_pictures.update(kept)
        # `.get` gives None for a page that has no number that can be trusted.
        pages.append(
            Page(result.physical_page, text, printed.get(result.physical_page), result.read_from)
        )
    warnings = [runaway_loops.warning(loop) for _, loops in cut_pages for loop in loops]
    # What the engine said of each page, in the order of the pages.
    warnings += [warning for result in results for warning in result.warnings]
    # What the engine left out of the body because it lies in a margin.
    warnings += margin_text.warnings(results)
    return Converted(pages, warnings + noise_cleaning.warnings(cleaned_pages), kept_pictures)
