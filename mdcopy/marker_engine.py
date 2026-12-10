"""The Marker adapter: the real PDF engine behind the engine seam.

Marker 1.10.2, with the text-recognition models of Surya 0.17.1, reads each
page from its picture. It is called as a library, at the versions pinned in
`requirements/`; none of its code is copied here, and the adapter carries no
processor of its own (spec section C).

How one request is answered:

1. The pages asked for are converted once, into Marker's document: layout,
   reading and Marker's own processors. This is where the time goes.
2. Each block Marker labelled a running header or footer is read straight
   from the document: its text and where it stands. One that is too large to
   be one (taller than 3.5% of the page and wider than a tenth of it, spec
   SQ-31) is marked to be kept in the body, and its page gets a warning.
3. Each block of text in the body that lies wholly inside a margin of its
   page, as the reading settings set the margins, is marked to be left out
   (spec section C, item 7, SQ-50). That comes after Marker's own labels:
   what it labelled a running header or footer is out already, and is not
   touched or counted. A list entry or a block of code so marked is also
   taken out of the list of blocks it stands in, because Marker writes
   those two whatever the mark says. These two marks, and that, are the
   only changes the adapter makes in Marker's document.
4. The body is rendered from the document as Markdown, once, and cut at
   Marker's page separators.
5. The edge lines are read straight from the document too, because a line
   Marker left out as repeated text is in no rendering (spec SQ-29). So a
   page number that stands in a margin is still read.
6. Each picture Marker found (its blocks labelled a picture or a figure)
   leaves its place in the body. Marker writes a picture into its Markdown
   only when it extracts its image, so it is always told to; the image is
   given back only when pictures are to be kept.

Marker's two options for keeping headers and footers are never used: once a
document has been rendered with them it no longer gives a clean body. They
switch off, on each header and footer block, the mark that keeps it out of
the output, and nothing switches it back, so a body rendered afterwards
carries every header and footer (seen on the reference machine). Their text
is read from Marker's document instead. Nor is `drop_repeated_text`
set, or any language-model service. Resolution and batch sizes are Marker's
defaults, but for "low video memory", which makes the batches smaller.

**Steps forward.** Marker and Surya count their own steps in progress bars
of the `tqdm` package: pages whose layout is found, lines read, model files
fetched. While the adapter loads or reads, every bar's step is reported to
the tool as well (`_each_step_reported`), at most one a second unless the
work changes or a bar is full, so that the line a run shows in a terminal
window moves while the engine works; what the tool writes as lines it thins
itself (`run_display.py`). Nothing of Marker's is changed for this; the bars
themselves are printed nowhere the user sees.

**The model files** are fetched by Surya, a bar for each file, 48 of them,
most smaller than a megabyte. The tool is told one figure instead: the
megabytes fetched so far, of all that was missing when the fetch began
(`to_fetch`). They are fetched when the engine is first loaded, or before
that by the install script, which asks (`fetch_model_files`, run through
`model_files.py`).

Marker counts pages from 0; the seam, like a PDF viewer, counts from 1. The
1 is added or taken away in `_physical_page` and `_markers_page` only.

Marker, Surya and PyTorch are imported only when a PDF is read, inside the
methods below, so that the rest of the tool, and its tests, run in an
environment without them, and a command that converts nothing does not wait
for them to load.

**Its own process.** The tool runs this adapter in a process of its own
(`engine_process.py`), and stops it by ending that process. In the process
itself there is nothing to stop: `stop` and `close` do nothing here.
"""

import contextlib
import dataclasses
import gc
import io
import importlib.metadata
import importlib.util
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Iterator, Sequence

from mdcopy.wording import to
from mdcopy.engine import (
    TO_FREE_MEMORY,
    BALANCED_MODE,
    FROM_IMAGE,
    FROM_PDF_TEXT,
    FORCED_OCR_ON,
    Box,
    EdgeLine,
    EngineDescription,
    EngineFailure,
    GraphicsCard,
    PageResult,
    Picture,
    Progress,
    ReadingSettings,
    RunningText,
    in_a_margin,
    place_of_a_picture,
)

# A block labelled a running header or footer that is taller than this share of
# the page, and wider than the next, is too large to be one (spec SQ-31, CH-25).
_TALLEST_RUNNING_TEXT = 0.035
_NARROWEST_KEPT_BLOCK = 0.10

# An edge line is centred in the top 15% or the bottom 17% of the page, is no
# taller than 3.5% of it and no longer than 150 characters (spec SQ-29, CH-25).
_HEAD_ZONE_ENDS = 0.15
_FOOT_ZONE_BEGINS = 0.83
_TALLEST_EDGE_LINE = 0.035
_LONGEST_EDGE_LINE = 150

# Marker's batch sizes with "low video memory" on: how many pages, or lines,
# each model is given at a time. The first three are those measured with
# Contexture's copy of the same models (about half the video memory, at a
# little over twice the time); the others are made small to match.
_SMALL_BATCHES = {
    "layout_batch_size": 2,
    "detection_batch_size": 2,
    "recognition_batch_size": 8,
    "ocr_error_batch_size": 2,
    "table_rec_batch_size": 2,
    "equation_batch_size": 8,
}

# A step forward is passed on at most this often, unless the work changes or
# a progress bar is full: often enough for the line a run shows in a terminal
# window to move about once a second, and no more often, since Surya's bars
# can step many times a second and each step goes over a pipe.
_SECONDS_BETWEEN_STEPS = 1

# What each of Marker's and Surya's progress bars counts, in the tool's words.
_IN_WORDS = {
    "Recognizing Layout": "finding the layout of each page",
    "Running OCR Error Detection": "checking the PDF's own text",
    "Detecting bboxes": "finding the lines of text",
    "Recognizing Text": "reading the lines of text",
    "Recognizing tables": "reading the tables",
}

# Marker's page separator in its Markdown, on a line of its own: the page's
# number in braces, then 48 hyphens.
_PAGE_SEPARATOR = re.compile(r"^\{(\d+)\}-{48}$", re.MULTILINE)
# A picture link in Marker's Markdown, `![](_page_3_Picture_1.jpeg)`: the
# file name Marker gave the picture's image is the first group.
_PICTURE_LINK = re.compile(r"!\[[^\]]*\]\(([^)\s]+)[^)]*\)")


# The versions the tool is made for, as `requirements/engine.txt` installs
# them, and as `describe` gives a version.
MARKER_PINNED = "1.10.2"
SURYA_PINNED = "0.17.1"
PINNED_VERSION = f"{MARKER_PINNED} (Surya {SURYA_PINNED})"

# The five model sets Marker loads, as Surya 0.17.1 names them, and the size
# in bytes of each with its list of files: 3,447,389,424 bytes in 48 files,
# 3.2 GB, the same on two accounts of the reference machine (9 December 2026).
# A set of another version of Surya has another name, and no size here.
_MODEL_SETS_BYTES = {
    "layout/2025_09_23": 1_445_594_819,
    "text_recognition/2025_09_23": 1_439_035_487,
    "table_recognition/2025_02_18": 211_235_404,
    "text_detection/2025_05_07": 76_939_626,
    "ocr_error_detection/2025_02_18": 274_584_088,
}
# All five together. The install script states this size before the engine is
# installed, and `mdcopy doctor` when none of the model files are there, in
# GB of 2^30 bytes: 3.2.
MODEL_FILES_BYTES = sum(_MODEL_SETS_BYTES.values())
_FIRST_DOWNLOAD_GB = round(MODEL_FILES_BYTES / 2**30, 1)
# Marker's font file, which it keeps inside its own package folder: 14.7 MB.
FONT_FILE_BYTES = 14_700_060


# What `convert` says before it asks whether to go on without a graphics
# card, and what `mdcopy doctor` says in its row. Both learn of the card from
# the engine, so they know only whether the engine can use one, not whether
# the computer has one: a card may be there and the install was answered n,
# or its driver is too old. So neither says that no card was found; only the
# install script, which looks for the card itself, says that (the user,
# 9 December 2026). The speeds were measured on the reference machine, and
# are given in the same words by `convert`, `doctor`, the install script and
# the README.
WITHOUT_ONE_A_PAGE_TAKES = "Without one a page takes about 4 minutes, not 5 to 10 seconds"
THE_ENGINE_IS_NOT_USING_A_GRAPHICS_CARD = "The engine is not using a graphics card."
WITHOUT_A_GRAPHICS_CARD = (
    f"{THE_ENGINE_IS_NOT_USING_A_GRAPHICS_CARD}\n{WITHOUT_ONE_A_PAGE_TAKES}."
)


def installed() -> bool:
    """Whether Marker can be imported in the environment the tool runs in. Imports nothing."""
    return importlib.util.find_spec("marker") is not None


class MarkerEngine:
    """Marker 1.10.2 with Surya 0.17.1, behind the engine seam. Its models are loaded by `load`, or at the first PDF read."""

    def __init__(self):
        self._models = None  # Marker's loaded models, once loaded

    def describe(self) -> EngineDescription:
        if not installed():
            return EngineDescription(
                name="Marker", version="", installed=False, pinned_version=PINNED_VERSION
            )
        from surya.settings import settings as surya_settings

        return EngineDescription(
            name="Marker",
            version=(
                f"{importlib.metadata.version('marker-pdf')} "
                f"(Surya {importlib.metadata.version('surya-ocr')})"
            ),
            model_files_present=_model_files_present(),
            graphics_card=_graphics_card(),
            pinned_version=PINNED_VERSION,
            first_download_gb=_FIRST_DOWNLOAD_GB,
            model_files_folder=Path(surya_settings.MODEL_CACHE_DIR),
        )

    def load(self, report: Callable[[Progress], None]) -> None:
        if self._models is not None:
            return
        report(Progress("loading the engine", 0, 1))
        # The model files are fetched here, a few GB, unless the install
        # script fetched them; and the font file Marker would otherwise fetch
        # at its first conversion, where the 15-minute rule watches.
        from marker.util import download_font

        with _each_step_reported(report, "loading the engine", to_fetch().model_files_bytes):
            self._models = _loaded_models()
            download_font()
        report(Progress("loading the engine", 1, 1))

    def page_count(self, pdf: Path) -> int:
        # pypdfium2 is the PDF library Marker itself reads PDFs with.
        import pypdfium2

        try:
            document = pypdfium2.PdfDocument(str(pdf))
        except pypdfium2.PdfiumError as error:
            raise EngineFailure(f"The engine could not open the PDF ({error}).") from None
        try:
            return len(document)
        finally:
            document.close()

    def read_pages(
        self,
        pdf: Path,
        physical_pages: Sequence[int],
        report: Callable[[Progress], None],
        how: ReadingSettings,
    ) -> list[PageResult]:
        import torch
        from marker.converters.pdf import PdfConverter

        settings = _marker_settings(physical_pages, how)
        self.load(report)
        report(Progress("reading pages", 0, len(physical_pages)))
        document = None
        try:
            with _each_step_reported(report, "working"):
                document = PdfConverter(artifact_dict=self._models, config=settings).build_document(str(pdf))
            results = _page_results(document, settings, how)
        except torch.cuda.OutOfMemoryError:
            raise EngineFailure(
                "The engine ran out of video memory.\n"
                + to("free some", "close other programs that use the graphics card")
            ) from None
        except MemoryError:
            raise EngineFailure(f"The engine ran out of memory.\n{TO_FREE_MEMORY}") from None
        finally:
            # Let go of the document and of the video memory it held, before the next batch.
            del document
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        report(Progress("reading pages", len(physical_pages), len(physical_pages)))
        return results

    def stop(self) -> None:
        # The tool stops the engine by ending its process (`engine_process.py`).
        pass

    def close(self) -> None:
        # The same: ending the process lets go of everything.
        pass


@dataclasses.dataclass(frozen=True)
class ToFetch:
    """What the engine has to fetch before it can read: nothing, once all of it is there."""

    model_sets: tuple[str, ...]  # the model sets that are not there, or not whole, as Surya names them
    model_files_bytes: int  # their size; a set this file has no size for counts nothing
    font_file_bytes: int  # the font file's size, or 0 when it is there
    folder: Path  # where Surya keeps the model files

    @property
    def nothing(self) -> bool:
        return not self.model_sets and not self.font_file_bytes


def to_fetch() -> ToFetch:
    """What is not yet where Surya keeps its model files, and Marker its font file.

    The models are the five Marker loads (`marker.models.create_model_dict`):
    each is there when its folder holds every file its list of files names.
    """
    from marker.settings import settings as marker_settings
    from surya.common.s3 import check_manifest
    from surya.settings import settings as surya_settings

    checkpoints = (
        surya_settings.LAYOUT_MODEL_CHECKPOINT,
        surya_settings.RECOGNITION_MODEL_CHECKPOINT,
        surya_settings.TABLE_REC_MODEL_CHECKPOINT,
        surya_settings.DETECTOR_MODEL_CHECKPOINT,
        surya_settings.OCR_ERROR_MODEL_CHECKPOINT,
    )
    model_sets = tuple(checkpoint.removeprefix("s3://") for checkpoint in checkpoints)
    missing = tuple(
        model_set
        for model_set in model_sets
        if not check_manifest(os.path.join(surya_settings.MODEL_CACHE_DIR, model_set))
    )
    return ToFetch(
        model_sets=missing,
        model_files_bytes=sum(_MODEL_SETS_BYTES.get(model_set, 0) for model_set in missing),
        font_file_bytes=0 if os.path.exists(marker_settings.FONT_PATH) else FONT_FILE_BYTES,
        folder=Path(surya_settings.MODEL_CACHE_DIR),
    )


def fetch_model_files(report: Callable[[Progress], None]) -> None:
    """Fetch what `to_fetch` names, and load nothing: what the install script does when the user says yes.

    Each model set is fetched by Surya's own function for it, which is what
    fetches it when a model is first loaded, and the font file by Marker's.
    An error of theirs (no connection, a full disk) is passed on as it is.
    """
    from marker.util import download_font
    from surya.common.s3 import download_directory
    from surya.settings import settings as surya_settings

    missing = to_fetch()
    with _each_step_reported(report, "fetching the model files", missing.model_files_bytes):
        for model_set in missing.model_sets:
            folder = os.path.join(surya_settings.MODEL_CACHE_DIR, model_set)
            os.makedirs(folder, exist_ok=True)
            download_directory(model_set, folder)
    if missing.font_file_bytes:
        # Marker's function shows no progress; the file is small.
        report(Progress("fetching the font file", 0, 1))
        download_font()
        report(Progress("fetching the font file", 1, 1))


def _model_files_present() -> bool:
    """Whether the model files and the font file are there, so that nothing has to be fetched first."""
    return to_fetch().nothing


def _graphics_card() -> GraphicsCard | None:
    """The graphics card Marker will read on, or None if it reads on the processor alone."""
    import torch
    from marker.settings import settings as marker_settings

    if marker_settings.TORCH_DEVICE_MODEL == "cuda":
        card = torch.cuda.get_device_properties(0)
        return GraphicsCard(card.name, round(card.total_memory / 2**30, 1))
    if marker_settings.TORCH_DEVICE_MODEL == "mps":
        # An Apple computer's graphics share its memory: there is no figure of its own.
        return GraphicsCard("Apple graphics", None)
    return None


@contextlib.contextmanager
def _each_step_reported(
    report: Callable[[Progress], None], doing: str, bytes_to_fetch: int = 0
) -> Iterator[None]:
    """While the block runs, report each step of every `tqdm` progress bar, in the tool's words.

    `tqdm.std.tqdm` is the class of every bar Marker and Surya make. Its
    `update`, which a bar calls at each step, is wrapped for the time of the
    block: the bar's own update, then the report. `doing` is said where a
    bar's work has no words of its own.

    Surya fetches the model files several at a time, each on a thread of its
    own with a bar of its own, which counts that file's bytes. Their steps
    are added up and reported as one: megabytes so far, of `bytes_to_fetch`.
    Should more arrive than that (a model set this file has no size for),
    the whole is said to be what has arrived.
    """
    from tqdm import std

    original = std.tqdm.update
    last = {"doing": None, "at": 0.0}
    fetch = {"bytes": 0, "said_whole": False}
    # The bars of a fetch step on several threads at once: one at a time here.
    one_at_a_time = threading.Lock()

    def update(bar, n=1):
        answer = original(bar, n)
        # A bar made with `disable` keeps no count and no description.
        description = getattr(bar, "desc", "") or ""
        with one_at_a_time:
            if description.startswith("Downloading"):
                if getattr(bar, "unit", "") != "B":
                    # Surya's count of the files in a model set. The megabytes say how far it is.
                    return answer
                fetch["bytes"] += n
                step = "fetching the model files (MB)"
                done, of = fetch["bytes"] // 2**20, max(bytes_to_fetch, fetch["bytes"]) // 2**20
                # Said once, when the last byte is in, and not at each step after it.
                full = fetch["bytes"] >= bytes_to_fetch > 0 and not fetch["said_whole"]
                fetch["said_whole"] = fetch["said_whole"] or full
            else:
                step = _IN_WORDS.get(description.rstrip(": "), doing)
                done, of = bar.n, bar.total or bar.n
                full = bar.total is not None and bar.n >= bar.total
            now = time.monotonic()
            if step != last["doing"] or full or now - last["at"] >= _SECONDS_BETWEEN_STEPS:
                last["doing"], last["at"] = step, now
                report(Progress(step, done, of))
        return answer

    std.tqdm.update = update
    try:
        yield
    finally:
        std.tqdm.update = original


def _loaded_models() -> dict:
    from marker.models import create_model_dict

    return create_model_dict()


def _marker_settings(physical_pages: Sequence[int], how: ReadingSettings) -> dict:
    """Marker's settings for reading these pages, `how` the run says. Every other setting is Marker's default."""
    if how.reading_mode == FORCED_OCR_ON:
        # Every page is read from its image, never from the PDF's own text.
        reading = {"force_ocr": True}
    elif how.reading_mode == BALANCED_MODE:
        # Marker decides page by page: it takes a page's words from the PDF's
        # own text where it judges that text usable, and reads the image
        # otherwise. With `strip_existing_ocr` it does not use a page's text
        # that is invisible (the usual form of an old OCR layer), and it also
        # reads from the image a page whose fonts are all missing or one image
        # covers it; a visible old layer on a page stored in pieces can pass.
        reading = {"force_ocr": False, "strip_existing_ocr": True}
    else:
        raise ValueError(f"The Marker adapter does not know the reading mode {how.reading_mode!r}.")
    settings = {
        **reading,
        # Marker's page separators, at which the body is cut into pages.
        "paginate_output": True,
        # Marker writes a picture's place into its Markdown only when it
        # extracts the picture's image, so it always does; the image is
        # thrown away unless pictures are to be kept.
        "extract_images": True,
        "page_range": [_markers_page(page) for page in physical_pages],
    }
    if not how.mathematics_reading:
        # One setting, read by Marker's reading step and its table step alike.
        settings["disable_ocr_math"] = True
    if how.low_video_memory:
        settings.update(_SMALL_BATCHES)
    return settings


def _page_results(document, settings: dict, how: ReadingSettings) -> list[PageResult]:
    """The seam's page results from Marker's converted document, one for each page in it, in order."""
    from marker.renderers.markdown import MarkdownRenderer

    # The running text has to be read, and the blocks too large to be running
    # text marked to be kept, before the body is rendered. Then, and also
    # before it is rendered, the text in the margins is marked to be left out.
    running = {page.page_id: _running_text(document, page, how) for page in document.pages}
    margin_words = {
        page.page_id: _leave_out_margin_text(document, page, how) for page in document.pages
    }
    rendered = MarkdownRenderer(settings)(document)
    bodies = _bodies(rendered.markdown)
    results = []
    for page in document.pages:
        physical_page = _physical_page(page.page_id)
        running_text, warnings = running[page.page_id]
        body, pictures = _pictures_in(
            bodies.get(page.page_id, ""), rendered.images, how.keep_pictures
        )
        results.append(
            PageResult(
                physical_page=physical_page,
                body=body,
                running_text=running_text,
                edge_lines=_edge_lines(document, page),
                read_from=FROM_IMAGE if page.text_extraction_method == "surya" else FROM_PDF_TEXT,
                warnings=warnings,
                pictures=pictures,
                margin_words=margin_words[page.page_id],
            )
        )
    return results


def _pictures_in(body: str, images: dict, keep_pictures: bool) -> tuple[str, tuple[Picture, ...]]:
    """The page's body with each of Marker's picture links made the place of a picture, and the pictures.

    `images` are the images Marker extracted, by the file name its links give
    them. A link to anything else is left as it is.
    """
    pictures = []

    def place(found: re.Match) -> str:
        image = images.get(found.group(1))
        if image is None:
            return found.group(0)
        number = len(pictures) + 1
        if keep_pictures:
            file, file_type = _as_a_file(image)
            pictures.append(Picture(number, file, file_type))
        else:
            pictures.append(Picture(number))
        return place_of_a_picture(number)

    return _PICTURE_LINK.sub(place, body), tuple(pictures)


def _as_a_file(image) -> tuple[bytes, str]:
    """A picture's image, as Marker gives it, as the bytes of an image file in the format Marker writes; and that format's file ending."""
    from marker.settings import settings as marker_settings

    file_format = marker_settings.OUTPUT_IMAGE_FORMAT
    # JPEG holds no transparency: an image with any is made plain colour first, as Marker does.
    if file_format.upper() in ("JPEG", "JPG") and image.mode != "RGB":
        image = image.convert("RGB")
    written = io.BytesIO()
    image.save(written, format=file_format)
    return written.getvalue(), file_format.lower()


def _physical_page(markers_page: int) -> int:
    return markers_page + 1


def _markers_page(physical_page: int) -> int:
    return physical_page - 1


def _running_text(
    document, page, how: ReadingSettings
) -> tuple[tuple[RunningText, ...], tuple[str, ...]]:
    """The page's running headers and footers, and those too large to be one, which are marked to be kept.

    Gives the running text, and a warning for each block kept in the body. A
    block with no text is passed over. A block that lies wholly inside a
    margin is never kept: it stays out, as Marker had it.
    """
    from marker.schema import BlockTypes

    running_text = []
    warnings = []
    for block in page.contained_blocks(document, (BlockTypes.PageHeader, BlockTypes.PageFooter)):
        text = _one_line(block.raw_text(document))
        if not text:
            continue
        kind = "header" if block.block_type == BlockTypes.PageHeader else "footer"
        box = _box_on(page, block)
        too_large = (
            box.bottom - box.top > _TALLEST_RUNNING_TEXT
            and box.right - box.left > _NARROWEST_KEPT_BLOCK
        )
        if too_large and not in_a_margin(box, how):
            # The adapter's mark in Marker's document that a block is kept:
            # it is rendered with the body, where it stands.
            block.ignore_for_output = False
            warnings.append(_kept_warning(kind, len(text.split()), _physical_page(page.page_id)))
        else:
            running_text.append(RunningText(kind, text, box))
    return tuple(running_text), tuple(warnings)


def _leave_out_margin_text(document, page, how: ReadingSettings) -> int:
    """Mark each block of text in the page's body that lies wholly inside a margin to be left out. Gives their words.

    A block of text is what Marker labelled text, a heading, a list entry, a
    note, a caption or code; a picture, a table or a formula set on a line
    of its own is never left out. A block Marker has left out already (a
    running header or footer, a line it took for repeated text) is not
    touched and not counted. The blocks are the page's own and those inside
    its groups: the entries of a list, the caption of a figure.

    The mark is Marker's own, `ignore_for_output`. Marker writes a list
    entry and a block of code whatever the mark says (read in its code:
    an empty entry, and the code itself), so those two are also taken out
    of the list of blocks they stand in, with Marker's own method for it,
    and a list left with no entry goes with its last one.
    """
    from marker.schema import BlockTypes

    text_labels = (
        BlockTypes.Text,
        BlockTypes.TextInlineMath,
        BlockTypes.SectionHeader,
        BlockTypes.ListItem,
        BlockTypes.Footnote,
        BlockTypes.Caption,
        BlockTypes.Code,
    )
    written_in_spite_of_the_mark = (BlockTypes.ListItem, BlockTypes.Code)
    groups = (
        BlockTypes.ListGroup,
        BlockTypes.FigureGroup,
        BlockTypes.PictureGroup,
        BlockTypes.TableGroup,
    )
    words = 0

    def leave_out_within(parent) -> None:
        """Go through the blocks `parent` holds, the page or one of its groups, and those inside each group."""
        # `nonlocal` lets this inner function add to the `words` above; a
        # plain `words += ...` here would make a new `words` of its own.
        nonlocal words
        # `list(...)` makes a copy, since the list itself may lose entries on the way.
        for block_id in list(parent.structure or []):
            block = page.get_block(block_id)
            if block.block_type in groups:
                had_entries = bool(block.structure)
                leave_out_within(block)
                if had_entries and not block.structure:
                    # A list every entry of which was taken out: Marker
                    # would still write the empty list.
                    parent.remove_structure_items([block_id])
            elif (
                block.block_type in text_labels
                and not block.ignore_for_output
                and in_a_margin(_box_on(page, block), how)
            ):
                words += len(block.raw_text(document).split())
                block.ignore_for_output = True
                if block.block_type in written_in_spite_of_the_mark:
                    parent.remove_structure_items([block_id])

    leave_out_within(page)
    return words


def _kept_warning(kind: str, words: int, physical_page: int) -> str:
    return (
        f"Text the engine labelled a running {kind} was kept in the body "
        f"on physical page {physical_page}: {words} {'word' if words == 1 else 'words'}."
    )


def _edge_lines(document, page) -> tuple[EdgeLine, ...]:
    """The page's edge lines: short lines at its very head or foot that Marker labelled as text or a heading.

    Only the page's own blocks are looked at, not the lines and words inside
    them, and only text and headings: so footnotes, lists, tables and
    captions are never edge lines. A line Marker left out of the body as
    repeated text counts as well.
    """
    from marker.schema import BlockTypes

    labels = (BlockTypes.Text, BlockTypes.TextInlineMath, BlockTypes.SectionHeader)
    lines = []
    for block_id in page.structure or []:
        block = page.get_block(block_id)
        if block.block_type not in labels:
            continue
        box = _box_on(page, block)
        centre = (box.top + box.bottom) / 2
        if _HEAD_ZONE_ENDS < centre < _FOOT_ZONE_BEGINS or box.bottom - box.top > _TALLEST_EDGE_LINE:
            continue
        text = _one_line(block.raw_text(document))
        if text and len(text) <= _LONGEST_EDGE_LINE:
            lines.append(EdgeLine(text, box, in_body=not block.ignore_for_output))
    return tuple(lines)


def _box_on(page, block) -> Box:
    """Where the block stands, as shares of its page's width and height."""
    page_left, page_top, _, _ = page.polygon.bbox
    width, height = page.polygon.width, page.polygon.height
    left, top, right, bottom = block.polygon.bbox
    return Box(
        (left - page_left) / width,
        (top - page_top) / height,
        (right - page_left) / width,
        (bottom - page_top) / height,
    )


def _one_line(text: str) -> str:
    """The text with every run of spaces and line ends made one space, and none at either end."""
    return " ".join(text.split())


def _bodies(markdown: str) -> dict[int, str]:
    """The Markdown cut at Marker's page separators: each page's body, by Marker's number for the page.

    `re.split` with a group in the pattern gives the text before the first
    separator, then each page's number and its text in turn.
    """
    parts = _PAGE_SEPARATOR.split(markdown)
    return {int(number): text.strip() for number, text in zip(parts[1::2], parts[2::2])}
