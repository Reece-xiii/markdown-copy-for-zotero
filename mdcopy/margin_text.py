"""Text in the margins: what a copy's warnings say of the text left out of its pages.

A block of text that lies wholly inside a margin of a PDF page is left out of
the body: a publisher's stamp printed down the side, for instance (spec
section C, item 7, SQ-50). The margins are three settings, in percent of the
page: the sides, the top and the bottom. It is one rule for all four edges,
and it comes after the engine's own labels: running headers and footers are
left out by those, and are not counted here.

The engine does the leaving out, because only it knows where a block stands
(`engine.in_a_margin` is the test of a box; the Marker adapter marks the
blocks). Each page result says how many words went. This module words the
one warning a copy carries for it.
"""

from typing import Sequence

from mdcopy.engine import PageResult


def warnings(results: Sequence[PageResult]) -> list[str]:
    """What the copy's warnings say of the text left out of the margins of these pages, its pages.

    One warning, which gives the words in all and names the pages; none
    where nothing was left out.
    """
    pages = [result.physical_page for result in results if result.margin_words]
    if not pages:
        return []
    words = sum(result.margin_words for result in results)
    return [
        f"Text in the margins was left out: {words} {'word' if words == 1 else 'words'} "
        f"on physical {'page' if len(pages) == 1 else 'pages'} {_in_runs(pages)}."
    ]


def _in_runs(pages: Sequence[int]) -> str:
    """The pages, in rising order, with pages that follow one another written as a run: "2, 4-6, 8"."""
    runs: list[list[int]] = []
    for page in pages:
        if runs and page == runs[-1][-1] + 1:
            runs[-1].append(page)
        else:
            runs.append([page])
    return ", ".join(
        str(run[0]) if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs
    )
