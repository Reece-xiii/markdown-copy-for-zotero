"""The finished page batches of a PDF whose copy is not written yet, kept in the catalogue.

A long book is read in page batches of 100 pages, and each takes the engine
several minutes. A batch the engine has finished is kept at once, so that a
run that is interrupted, or a file that is skipped or fails later on, does
not cost those minutes again: the next attempt at the file goes on from the
first batch that was not finished. Once the copy is written its batches are
dropped.

Batches are kept as the engine gave them, before anything is done to their
text, because what the tool does to the text (printed page numbers above
all) looks at the whole PDF at once. A picture's image is kept with its page.

Kept batches are used only for the same file, read the same way: by the
same engine at the same version, told the same reading settings, in batches
of the same size. What they were made from is written down with them, as one
line of text (`made_from`), and a batch made from anything else is not used.
Every reading setting the engine is told is in that line, whether it comes
from the settings or from `convert` for one run: a setting added to
`ReadingSettings` is in it without more ado.
"""

import base64
import dataclasses
import json

from mdcopy.catalogue import Catalogue
from mdcopy.engine import (
    Box,
    EdgeLine,
    EngineDescription,
    PageResult,
    Picture,
    ReadingSettings,
    RunningText,
)


# The layout of a kept page result. Raise it when a page result gains a
# field: a batch kept before then lacks it, and is read again. 2 since
# pictures (ticket 15), 3 since the words left out of the margins (ticket 27).
PAGE_RESULTS_LAYOUT = 3


def made_from(
    source_fingerprint: str | None,
    engine: EngineDescription,
    how: ReadingSettings,
    batch_size: int,
) -> str:
    """What a batch of this file, read this way, was made from, in one line of text."""
    return json.dumps(
        {
            "source": source_fingerprint,
            "engine": f"{engine.name} {engine.version}",
            # `asdict` gives every field of the record by its name.
            "reading": dataclasses.asdict(how),
            "page_batch_size": batch_size,
            "page_results": PAGE_RESULTS_LAYOUT,
        },
        sort_keys=True,
    )


class KeptBatches:
    """The finished page batches of one attachment's PDF, as the catalogue keeps them."""

    def __init__(self, the_catalogue: Catalogue, attachment_key: str, made_from: str):
        self._catalogue = the_catalogue
        self._attachment_key = attachment_key
        self._made_from = made_from

    def finished(self) -> dict[int, list[PageResult]]:
        """The batches finished so far, each by its first page. Those made from anything else are left out."""
        kept = self._catalogue.kept_batches(self._attachment_key, self._made_from)
        return {first_page: _page_results(text) for first_page, text in kept.items()}

    def keep(self, results: list[PageResult]) -> None:
        """Keep a batch the engine has finished, in place of any kept batch made from something else."""
        self._catalogue.keep_batch(
            self._attachment_key, self._made_from, results[0].physical_page, _as_text(results)
        )

    def drop(self) -> None:
        """Let go of every batch of this attachment: its copy is written."""
        self._catalogue.drop_batches(self._attachment_key)


def _as_text(results: list[PageResult]) -> str:
    """The page results as JSON text, which the catalogue keeps as it is.

    JSON writes every letter outside plain English as its number, so half of
    a character that has lost its other half, which SQLite would refuse,
    goes in as a number too and comes back exactly as it was.
    """
    return json.dumps(
        [
            {
                "physical_page": result.physical_page,
                "body": result.body,
                "running_text": [
                    [running.kind, running.text, _box_as_list(running.box)]
                    for running in result.running_text
                ],
                "edge_lines": [
                    [line.text, _box_as_list(line.box), line.in_body] for line in result.edge_lines
                ],
                "read_from": result.read_from,
                "warnings": list(result.warnings),
                "pictures": [
                    [picture.number, _image_as_text(picture.image), picture.file_type]
                    for picture in result.pictures
                ],
                "margin_words": result.margin_words,
            }
            for result in results
        ]
    )


def _page_results(text: str) -> list[PageResult]:
    """The page results back from the JSON text `_as_text` wrote."""
    return [
        PageResult(
            physical_page=page["physical_page"],
            body=page["body"],
            running_text=tuple(
                RunningText(kind, text, _box_from_list(box)) for kind, text, box in page["running_text"]
            ),
            edge_lines=tuple(
                EdgeLine(text, _box_from_list(box), in_body) for text, box, in_body in page["edge_lines"]
            ),
            read_from=page["read_from"],
            warnings=tuple(page["warnings"]),
            pictures=tuple(
                Picture(number, _image_from_text(image), file_type)
                for number, image, file_type in page["pictures"]
            ),
            margin_words=page["margin_words"],
        )
        for page in json.loads(text)
    ]


def _image_as_text(image: bytes | None) -> str | None:
    """A picture's image as text that JSON can hold: base64, which writes any bytes as letters and digits."""
    return None if image is None else base64.b64encode(image).decode("ascii")


def _image_from_text(text: str | None) -> bytes | None:
    return None if text is None else base64.b64decode(text)


def _box_as_list(box: Box | None) -> list[float] | None:
    return None if box is None else [box.left, box.top, box.right, box.bottom]


def _box_from_list(sides: list[float] | None) -> Box | None:
    # `*sides` hands the four numbers over as four arguments, in order.
    return None if sides is None else Box(*sides)
