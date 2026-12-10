"""The EPUB channel: an EPUB becomes a copy directly, with no OCR and no engine.

An EPUB is a ZIP archive of web pages (XHTML) with a few files of its own
that say what is in it. `META-INF/container.xml` names the package file; the
package file lists every part of the book (its "manifest") and the order of
reading (its "spine"). This channel reads the web pages in that order and
writes them as Markdown (spec, section F).

**Its dependencies** (spec CH-7, and the user's choice SQ-42): Python's own
`zipfile` opens the archive, `xml.etree` reads the package file and `html.parser`
reads the navigation documents; markdownify, on BeautifulSoup, turns the web
pages into Markdown. Both are the tool's own (`requirements/tool.txt`), not
borrowed from the PDF engine's packages.

**How a web page becomes Markdown.** BeautifulSoup reads it, and the tool
prepares it (`_prepare`): it puts an element of its own at each place a
printed page begins and at each place an entry of the contents list points
to, each moved where it belongs, and writes the cells of tables used for
layout as paragraphs. markdownify then converts the page, with a method of
the tool's own for each of those elements, for pictures and for the blocks
that may become an entry's heading (`_Converter`).
"""

import posixpath
import re
import zipfile
import zlib
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

from bs4 import BeautifulSoup, Declaration, NavigableString, ProcessingInstruction, Tag
from markdownify import ATX, MarkdownConverter

from mdcopy import pictures
from mdcopy.library import Converted, Page, PrintedPage


class EpubUnreadable(Exception):
    """Raised when an EPUB cannot be read. Its message is the reason, in words for the user."""


# The kinds of file a web page of a book can be, by the type the package file gives it.
WEB_PAGE_TYPES = ("application/xhtml+xml", "text/html")
# The type of an EPUB 2 contents list.
NCX_TYPE = "application/x-dtbncx+xml"


def read_epub(epub: Path, keep_pictures_in: str | None = None) -> Converted:
    """Read an EPUB and give back what its copy is made of.

    `keep_pictures_in` is the name of the copy's subfolder where its
    pictures are to be kept; None where they are left out.

    Raises `EpubUnreadable`, with the reason, when the file cannot be read as an EPUB.
    """
    try:
        archive = zipfile.ZipFile(epub)
    except zipfile.BadZipFile:
        # Every EPUB is a ZIP archive, and this is none.
        raise EpubUnreadable("The file is not an EPUB.") from None
    with archive:
        book = _Book(archive)
        warnings = []
        # An entry of the contents list is used only if the place it points
        # to is in the book. A list with none such is no use: the book's own
        # headings then stand as the book marks them.
        contents = _entries_in_the_book(book)
        left_out = len(book.contents) - len(contents)
        if not contents:
            warnings.append(NO_USABLE_CONTENTS_LIST)
        elif left_out == 1:
            warnings.append(
                "1 entry of the EPUB's contents list points to a place that is not in the "
                "book, so it is not a heading."
            )
        elif left_out:
            warnings.append(
                f"{left_out} entries of the EPUB's contents list point to places that are "
                "not in the book, so they are not headings."
            )
        kept = _PicturesKept(book, keep_pictures_in) if keep_pictures_in is not None else None
        pages = _pages_of(book, contents, kept)
        if not any(page.printed_page for page in pages):
            warnings.append(NO_PRINT_PAGE_NUMBERS)
        return Converted(pages=pages, warnings=warnings, pictures=kept.files if kept else {})


class _Book:
    """What the package file says of a book: its web pages in the order of reading."""

    def __init__(self, archive: zipfile.ZipFile):
        self.archive = archive
        package_path = self._package_path()
        package = self._xml(package_path)
        folder = posixpath.dirname(package_path)
        # by the id the package file gives each part: its path in the archive, and its type
        self.manifest: dict[str, tuple[str, str]] = {}
        for item in _elements(package, "item"):
            href = item.get("href")
            if item.get("id") and href:
                self.manifest[item.get("id")] = (
                    _resolved(folder, href),
                    item.get("media-type", ""),
                )
        self.reading_order = [
            self.manifest[itemref.get("idref")][0]
            for itemref in _elements(package, "itemref")
            if itemref.get("idref") in self.manifest
            and self.manifest[itemref.get("idref")][1] in WEB_PAGE_TYPES
        ]
        self._refuse_if_locked()
        # The book's contents list, and where each page of the print edition
        # begins (by web page and id, the page's number), if it says.
        self.contents: list[Entry] = []
        self.page_list: dict[tuple[str, str], str] = {}
        # EPUB 3 keeps both lists in its navigation document, the part whose
        # properties say "nav"; EPUB 2 keeps them in its NCX, the part the
        # spine names as its "toc", or else the part of the NCX's type. A
        # book may have both, for older readers: what the first lacks is
        # taken from the second.
        for item in _elements(package, "item"):
            if "nav" in item.get("properties", "").split() and item.get("id") in self.manifest:
                path = self.manifest[item.get("id")][0]
                reader = _NavigationReader(posixpath.dirname(path))
                reader.feed(self.text_of(path))
                reader.close()
                self.contents = reader.lists["toc"]
                self.page_list = _by_place(reader.lists["page-list"])
                break
        spine = next(iter(_elements(package, "spine")), None)
        ncx_id = spine.get("toc") if spine is not None else None
        if ncx_id not in self.manifest:
            ncx_id = next(
                (id for id, (_, kind) in self.manifest.items() if kind == NCX_TYPE), None
            )
        if ncx_id is not None and not (self.contents and self.page_list):
            path = self.manifest[ncx_id][0]
            ncx = self._xml(path)
            folder = posixpath.dirname(path)
            for nav_map in _elements(ncx, "navMap")[:1]:
                self.contents = self.contents or _ncx_entries(nav_map, folder, level=1)
            targets = [
                _ncx_entry(target, folder, level=1) for target in _elements(ncx, "pageTarget")
            ]
            self.page_list = self.page_list or _by_place(
                [target for target in targets if target is not None]
            )

    def _package_path(self) -> str:
        container = self._xml("META-INF/container.xml")
        for rootfile in _elements(container, "rootfile"):
            if rootfile.get("full-path"):
                return rootfile.get("full-path")
        raise EpubUnreadable("The EPUB does not say where its package file is.")

    def _xml(self, path: str) -> ElementTree.Element:
        try:
            return ElementTree.fromstring(self.read(path))
        except ElementTree.ParseError as error:
            raise EpubUnreadable(f"The EPUB's file {path} cannot be read ({error}).") from None

    def read(self, path: str) -> bytes:
        """One file of the archive, as it is stored there."""
        try:
            return self.archive.read(path)
        except KeyError:
            raise EpubUnreadable(f"The EPUB is not complete: it has no {path}.") from None
        # A file whose packed bytes are damaged, by a download cut short for example.
        except (zipfile.BadZipFile, zlib.error):
            raise EpubUnreadable(f"The EPUB is damaged: its file {path} cannot be unpacked.") from None

    def _refuse_if_locked(self) -> None:
        """Raise EpubUnreadable if the text of any web page is encrypted.

        `META-INF/encryption.xml` lists the files of the archive that are
        encrypted. A book with copy protection (DRM) has its text there; a
        book whose publisher obscured the fonts it embeds has only those,
        and can be read.
        """
        if "META-INF/encryption.xml" not in self.archive.namelist():
            return
        locked = {
            posixpath.normpath(unquote(reference.get("URI", "")))
            for reference in _elements(self._xml("META-INF/encryption.xml"), "CipherReference")
        }
        if locked & set(self.reading_order):
            raise EpubUnreadable("The EPUB is copy-protected (DRM) and cannot be read.")

    def text_of(self, path: str) -> str:
        """A web page of the book, as text.

        An EPUB's pages are in UTF-8 or UTF-16. A page may begin with a
        byte-order mark, which says which, and is not part of the text.
        Bytes that are not text in UTF-8 become a mark in their place.
        """
        content = self.read(path)
        if content.startswith((b"\xff\xfe", b"\xfe\xff")):
            return content.decode("utf-16", errors="replace")
        return content.decode("utf-8-sig", errors="replace")


def _elements(root: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    """Every element under `root` with this name, whatever namespace it is in."""
    return [element for element in root.iter() if _name(element) == name]


def _name(element: ElementTree.Element) -> str:
    """An element's name without its namespace."""
    # ElementTree writes a name in a namespace as "{the namespace}name".
    return element.tag.rsplit("}", 1)[-1]


def _resolved(folder: str, href: str) -> str:
    """The path in the archive that a link from a file in `folder` points to, without its #part."""
    href = unquote(href.partition("#")[0])
    return posixpath.normpath(posixpath.join(folder, href)) if href else ""


@dataclass(frozen=True)
class Entry:
    """One entry of a book's contents list."""

    level: int  # how deep it is nested: 1 for an entry at the top
    label: str  # what the contents list calls it
    path: str  # the web page it points to, as a path in the archive
    fragment: str  # the id of the place in that page it points to; empty for the page's start


class _NavigationReader(HTMLParser):
    """Reads the contents list and the page list out of an EPUB 3 navigation document.

    The contents list is the `<nav>` whose `epub:type` says "toc", the page
    list the one that says "page-list". The entries of each are links in
    lists inside lists: an entry's level is how many lists deep its link
    stands.
    """

    def __init__(self, folder: str):
        super().__init__(convert_charrefs=True)
        self.lists: dict[str, list[Entry]] = {"toc": [], "page-list": []}
        self._folder = folder
        self._in: str | None = None  # which of the two lists is being read
        self._lists_deep = 0
        self._link: str | None = None  # where the link being read points
        self._label: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "nav":
            kinds = (attributes.get("epub:type") or "").split()
            self._in = next((kind for kind in self.lists if kind in kinds), None)
            self._lists_deep = 0
        elif self._in is None:
            return
        elif tag == "ol":
            self._lists_deep += 1
        elif tag == "a" and attributes.get("href"):
            self._link = attributes["href"]
            self._label = []

    def handle_endtag(self, tag):
        if self._in is None:
            return
        if tag == "nav":
            self._in = None
        elif tag == "ol":
            self._lists_deep -= 1
        elif tag == "a" and self._link is not None:
            self.lists[self._in].append(
                Entry(
                    level=max(self._lists_deep, 1),
                    label=_collapsed("".join(self._label)),
                    path=_resolved(self._folder, self._link),
                    fragment=unquote(self._link.partition("#")[2]),
                )
            )
            self._link = None

    def handle_data(self, data):
        if self._link is not None:
            self._label.append(data)


def _ncx_entries(parent: ElementTree.Element, folder: str, level: int) -> list[Entry]:
    """The entries of an NCX's contents list under `parent`, each followed by those inside it.

    An entry is a navigation point; the navigation points inside it are one level deeper.
    """
    entries = []
    for point in parent:
        if _name(point) != "navPoint":
            continue
        entry = _ncx_entry(point, folder, level)
        if entry is not None:
            entries.append(entry)
        entries.extend(_ncx_entries(point, folder, level + 1))
    return entries


def _ncx_entry(point: ElementTree.Element, folder: str, level: int) -> Entry | None:
    """A navigation point or page target of an NCX as an entry: its label and the place it points to.

    None if it points nowhere. Its own label and content are among its
    children; the navigation points inside it have theirs further down.
    """
    label = next((child for child in point if _name(child) == "navLabel"), None)
    content = next((child for child in point if _name(child) == "content"), None)
    source = content.get("src", "") if content is not None else ""
    if not source:
        return None
    return Entry(
        level=level,
        label=_collapsed("".join(label.itertext())) if label is not None else "",
        path=_resolved(folder, source),
        fragment=unquote(source.partition("#")[2]),
    )


def _by_place(entries: list[Entry]) -> dict[tuple[str, str], str]:
    """The entries of a page list, as the page number by the place it points to."""
    return {(entry.path, entry.fragment): entry.label for entry in entries if entry.label}


def _collapsed(text: str) -> str:
    """The text with each run of spaces and line ends made one space, as a web page shows it."""
    return re.sub(r"[ \t\r\n\f]+", " ", text).strip()


NO_PRINT_PAGE_NUMBERS = (
    "The EPUB records no page numbers of the print edition, so the copy has no printed "
    "markers: cite it by chapter and section."
)
NO_USABLE_CONTENTS_LIST = (
    "The EPUB has no contents list that could be used, so its headings are at the "
    "levels the book itself marks."
)


def _entries_in_the_book(book: _Book) -> list[Entry]:
    """The entries of the book's contents list that point to a place in the book."""
    places: dict[str, set[str]] = {}  # by web page, the ids in it; "" is its start
    for path in book.reading_order:
        finder = _PlaceFinder()
        finder.feed(book.text_of(path))
        finder.close()
        places[path] = finder.places | {""}
    return [entry for entry in book.contents if entry.fragment in places.get(entry.path, ())]


class _PlaceFinder(HTMLParser):
    """Finds every place in a web page that a link can point to: each id, and each old-style name."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.places: set[str] = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("id", "name") and value:
                self.places.add(value)


def _pages_of(book: _Book, contents: list[Entry], kept: "_PicturesKept | None") -> list[Page]:
    """The copy's pages: the book's web pages as Markdown, cut at each printed page marker.

    Each web page is prepared (`_prepare`) and then converted by markdownify
    (`_Converter`). One converter does the whole book, because an entry of
    the contents list may wait from one web page to the next for its heading.
    Pictures are left out, or kept by `kept`.
    """
    entries_at: dict[tuple[str, str], list[Entry]] = {}
    for entry in contents:
        entries_at.setdefault((entry.path, entry.fragment), []).append(entry)
    converter = _Converter(own_levels=not contents, kept=kept)
    parts = []
    for path in book.reading_order:
        page = BeautifulSoup(book.text_of(path), "html.parser")
        _prepare(page, path, entries_at, book.page_list)
        parts.append(converter.convert_soup(page.body or page))
    # Entries whose place was reached with no text after it are headings at the end.
    parts.append(converter.headings_still_waiting())
    return _cut_at_the_markers("\n\n".join(part for part in parts if part.strip()))


HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
# Elements that stand as blocks of their own: a cell that holds one is a
# cell of a table used for layout, and text loose among them is a paragraph.
BLOCKS = HEADINGS + (
    "p", "div", "blockquote", "ul", "ol", "li", "dl", "dt", "dd", "section", "article",
    "aside", "header", "footer", "main", "nav", "figure", "figcaption", "address", "hr",
    "table", "pre",
)  # fmt: skip
# Elements that hold blocks, inside which a run of text loose among the
# blocks is made a paragraph, so that it can be an entry's heading.
HOLDERS_OF_BLOCKS = (
    "body", "div", "section", "article", "aside", "header", "footer", "main", "figure",
    "blockquote",
)  # fmt: skip
# What a printed page marker must not cut in two: italics and the other marks
# inside a line, a heading, a table. A marker inside one goes after it.
NOT_TO_BE_CUT = HEADINGS + (
    "i", "em", "cite", "dfn", "var", "b", "strong", "sup", "sub", "a", "table",
)  # fmt: skip
# What stands where a picture was left out. A copy of an EPUB has no physical
# pages for it to name.
PICTURE_NOT_KEPT = pictures.not_kept(None)
# The attribute in which `_prepare` puts the path in the archive of the
# picture an `<img>` or a drawing's `<image>` shows.
PICTURE_PATH = "mdcopy-path"
# The elements of the tool's own that `_prepare` puts in a page.
PAGE_MARKER = "mdcopy-page"
ENTRY_MARKER = "mdcopy-entry"
# Around a page's number on the line that stands for a printed page marker
# until the Markdown is cut into pages: a character of Unicode's private
# use area, which no book's text has.
MARKER_EDGE = chr(0xE000)


# -- preparing a web page ---------------------------------------------------
#
# Before markdownify converts a web page, the tool puts in it an element of
# its own at each place where a printed page begins and at each place an
# entry of the contents list points to, each already where it belongs, and
# writes the cells of tables used for layout as paragraphs.


def _prepare(page: BeautifulSoup, path: str, entries_at: dict, page_list: dict) -> None:
    # A table's column widths hold no text, and markdownify takes a first row
    # with them before it for a later one, and leaves out its head line.
    for element in page.find_all(("head", "script", "style", "colgroup", "col")):
        element.decompose()
    # The XML declaration at the top of a web page, and any like it, is not text.
    for declaration in page.find_all(string=lambda s: isinstance(s, (Declaration, ProcessingInstruction))):
        declaration.extract()
    _write_layout_tables_as_paragraphs(page)
    # Where each picture is in the archive: its address is from this web page.
    for shown in page.find_all(("img", "image")):
        address = shown.get("src") or shown.get("href") or shown.get("xlink:href") or ""
        shown[PICTURE_PATH] = _resolved(posixpath.dirname(path), address)
    body = page.body or page
    for element in list(page.find_all(True)):
        if element.decomposed or element.parent is None:
            continue  # inside an element already taken out
        _mark_the_places_of(element, page, path, entries_at, page_list)
    # Where a web page itself is the place: its start.
    for entry in reversed(entries_at.get((path, ""), [])):
        body.insert(0, _entry_marker(page, entry))
    if page_list.get((path, "")):
        body.insert(0, _page_marker(page, page_list[(path, "")]))
    _keep_page_markers_from_cutting(page)
    _make_loose_text_paragraphs(page)


def _mark_the_places_of(element, page, path, entries_at, page_list) -> None:
    """Put the page marker and the entries that belong at this element, and take it out if hidden."""
    listed = None  # the number of the page that begins here, by the book's page list
    reached = []  # the entries of the contents list that point here
    for name in ("id", "name"):
        if element.get(name):
            listed = listed or page_list.get((path, element[name]))
            reached += entries_at.get((path, element[name]), [])
    hidden = element.has_attr("hidden")
    # A page break counts even when the book hides it, as books often do. Its
    # number is the page list's, its title, its label, or else its own text,
    # which is then not part of the text.
    if _is_a_page_break(element.attrs):
        number = listed or element.get("title") or element.get("aria-label")
        number = _collapsed(number or element.get_text())
        for entry in reached:
            element.insert_before(_entry_marker(page, entry))
        if number:
            element.replace_with(_page_marker(page, number))
        else:
            element.decompose()
        return
    # An element the page list points to: the page begins before it.
    if listed:
        element.insert_before(_page_marker(page, listed))
    for entry in reached:
        _place_the_entry(page, element, _entry_marker(page, entry), hidden)
    if hidden:
        element.decompose()


def _place_the_entry(page, element, marker, hidden: bool) -> None:
    """Put an entry's marker at the element it points to.

    Into a block, as its first child, so that the block is the first the
    entry meets. Before anything else. And if text of the block it stands
    in comes before it, after that block: the text before its place is not
    under its heading.
    """
    if element.name in BLOCKS and not hidden:
        element.insert(0, marker)
    else:
        element.insert_before(marker)
    block = marker.find_parent(BLOCKS)
    if block is None or block.name == "table" or marker.find_parent(("td", "th")):
        return
    if _text_before(marker, block):
        block.insert_after(marker.extract())


def _keep_page_markers_from_cutting(page) -> None:
    """Move each page marker that stands inside italics, a heading or a table to just after it."""
    last_moved_after: dict[int, object] = {}  # by the element it was moved out of
    for marker in page.find_all(PAGE_MARKER):
        outermost = None
        for parent in marker.parents:
            if parent.name in NOT_TO_BE_CUT:
                outermost = parent
        if outermost is None:
            continue
        after = last_moved_after.get(id(outermost), outermost)
        after.insert_after(marker.extract())
        last_moved_after[id(outermost)] = marker
    # A page that begins with a block begins before it: a list item's mark,
    # or the headings an entry brings to a paragraph, would otherwise be
    # written in front of the marker.
    for marker in page.find_all(PAGE_MARKER):
        block = marker.find_parent(BLOCKS)
        while block is not None and block.name != "table" and not _text_before(marker, block):
            block.insert_before(marker.extract())
            block = marker.find_parent(BLOCKS)


def _text_before(marker, block) -> bool:
    """Whether any text of the block comes before the marker."""
    for before in marker.previous_elements:
        if before is block:
            return False
        if isinstance(before, NavigableString) and str(before).strip():
            return True
    return False


def _write_layout_tables_as_paragraphs(page) -> None:
    """Write the cells of each table used for layout as paragraphs, in their order.

    A table is used for layout if a cell of it holds another table, or more
    than one paragraph or other block (the user, 7 December 2026): a real
    table may set each cell's text in a paragraph of its own. A table inside
    one is part of the same layout. Innermost first, so that a cell has only paragraphs
    left in it when the table around it is written out.
    """
    tables = page.find_all("table")
    # By identity: BeautifulSoup counts two elements as equal when their
    # content is, and a table's content changes as the ones inside it go.
    layout = set()
    for table in tables:
        if id(table.find_parent("table")) in layout or any(
            cell.find("table") is not None or len(cell.find_all(BLOCKS, limit=2)) > 1
            for cell in table.find_all(("td", "th"))
        ):
            layout.add(id(table))
    for table in reversed(tables):
        if id(table) not in layout:
            continue
        written = []
        for cell in table.find_all(("td", "th", "caption")):
            if cell.find(BLOCKS) is not None:
                written += [child.extract() for child in list(cell.contents)]
            elif cell.get_text().strip() or cell.find(("img", "svg")):
                paragraph = page.new_tag("p")
                for child in list(cell.contents):
                    paragraph.append(child.extract())
                written.append(paragraph)
        if written:
            table.replace_with(*written)
        else:
            table.decompose()


def _make_loose_text_paragraphs(page) -> None:
    """Make each run of text that stands loose among blocks a paragraph of its own."""
    for holder in page.find_all(HOLDERS_OF_BLOCKS):
        run = []
        for child in list(holder.children) + [None]:
            if child is not None and not (
                isinstance(child, Tag) and child.name in BLOCKS + (PAGE_MARKER, ENTRY_MARKER)
            ):
                run.append(child)
                continue
            if any(str(piece).strip() for piece in run if isinstance(piece, NavigableString)) or any(
                isinstance(piece, Tag) for piece in run
            ):
                paragraph = page.new_tag("p")
                run[0].insert_before(paragraph)
                for piece in run:
                    paragraph.append(piece.extract())
            run = []


def _page_marker(page, number: str):
    return page.new_tag(PAGE_MARKER, attrs={"number": number})


def _entry_marker(page, entry: Entry):
    marker = page.new_tag(ENTRY_MARKER)
    marker.entry = entry  # the entry itself, for the converter
    return marker


# -- converting it ----------------------------------------------------------


def _marked(mark: str):
    """The method that marks the text of an element inside a line: italics, bold, a note number.

    markdownify's own moves a space at either end outside the mark, as
    Markdown needs ("* word*" is not italics), but drops a line break there,
    which glues two words together. This one moves both outside.
    """
    closing = mark.replace("<", "</") if mark.startswith("<") else mark

    def convert(self, el, text, parent_tags):
        if "_noformat" in parent_tags:
            return text
        words = text.strip(" \n")
        if not words:
            return text
        before = text[: len(text) - len(text.lstrip(" \n"))]
        after = text[len(text.rstrip(" \n")) :]
        return f"{before}{mark}{words}{closing}{after}"

    return convert


class _Converter(MarkdownConverter):
    """markdownify, with the tool's three requirements and its escaping.

    markdownify calls `convert_<tag>` for each element, after converting
    what is inside it: the methods here are the tool's own for its two
    markers, for pictures, and for the blocks that may become an entry's
    heading.
    """

    def __init__(self, own_levels: bool, kept: "_PicturesKept | None"):
        super().__init__(
            heading_style=ATX,
            bullets="-",
            sup_symbol="<sup>",
            sub_symbol="<sub>",
            table_infer_header=True,
        )
        # With no contents list to use, the book's own heading levels stand.
        self._own_levels = own_levels
        # The pictures kept, if they are.
        self._kept = kept
        # Entries whose place has been reached, waiting for the heading they become.
        self._waiting: list[Entry] = []
        # The level of the last entry that became a heading. A heading the
        # contents list does not name sits one level below it.
        self._under_level = 0

    # Our escaping, not markdownify's: see `_escaped`.
    def escape(self, text, parent_tags):
        return _escaped(text)

    # A link is its text.
    def convert_a(self, el, text, parent_tags):
        return text

    # Marks inside a line. Titles of works, terms being defined and
    # variables are in italics, as in print.
    convert_i = convert_em = convert_cite = convert_dfn = convert_var = _marked("*")
    convert_b = convert_strong = _marked("**")
    convert_sup = _marked("<sup>")
    convert_sub = _marked("<sub>")

    # An upright stroke in a cell's text would end the cell: it is escaped.
    def convert_td(self, el, text, parent_tags):
        return super().convert_td(el, _strokes_escaped(text), parent_tags)

    def convert_th(self, el, text, parent_tags):
        return super().convert_th(el, _strokes_escaped(text), parent_tags)

    def convert_img(self, el, text, parent_tags):
        if self._kept is None:
            return PICTURE_NOT_KEPT
        return self._kept.standing_for(el.get(PICTURE_PATH, ""))

    # What is inside a drawing, words included, is not read. A drawing that
    # shows a picture of the book's, as a cover often is, is kept as that
    # picture; a drawing of its own is not kept.
    def convert_svg(self, el, text, parent_tags):
        shown = el.find("image")
        if self._kept is None or shown is None:
            return PICTURE_NOT_KEPT
        return self._kept.standing_for(shown.get(PICTURE_PATH, ""))

    def convert_mdcopy_page(self, el, text, parent_tags):
        return f"\n\n{MARKER_EDGE}{el['number']}{MARKER_EDGE}\n\n"

    def convert_mdcopy_entry(self, el, text, parent_tags):
        self._waiting.append(el.entry)
        return ""

    def convert_hN(self, n, el, text, parent_tags):
        if "_inline" in parent_tags:
            return text
        before, level = self._the_heading_of(text, n)
        return before + super().convert_hN(level, el, text, parent_tags)

    def convert_p(self, el, text, parent_tags):
        paragraph = super().convert_p(el, text, parent_tags)
        if "_inline" in parent_tags or not self._waiting:
            return _escaped_at_line_starts(paragraph)
        words = paragraph.strip()
        if not _plain_words(words):
            # A picture alone, an ornament before a chapter's title for
            # example, is not the block an entry of the contents list waits for.
            return _escaped_at_line_starts(paragraph)
        before, level = self._the_heading_of(words, 0)
        if level:
            # A heading is one line in Markdown.
            return before + "\n\n" + _heading_line(level, " ".join(words.split())) + "\n\n"
        return before + _escaped_at_line_starts(paragraph)

    def _the_heading_of(self, text: str, heading: int) -> tuple[str, int]:
        """Which waiting entry a block of the book is the heading of, if any; and its level.

        Gives the headings the waiting entries before it bring of their own
        words, and the block's level as a heading (0: a paragraph). The
        first block after an entry's place is its heading if it says what
        the entry says; failing that, if it is a heading at all, it is the
        last waiting entry's. Entries after it at the same place wait for
        the blocks that follow.
        """
        waiting, self._waiting = self._waiting, []
        claims = _claimant(waiting, text, heading) if waiting else None
        if claims is None:
            before = self._headings_of_their_own(waiting)
            return before, heading if self._own_levels else heading and self._under_level + 1
        at = waiting.index(claims)
        before = self._headings_of_their_own(waiting[:at])
        self._waiting = waiting[at + 1 :]
        self._under_level = claims.level
        return before, claims.level

    def _headings_of_their_own(self, entries: list[Entry]) -> str:
        lines = []
        for entry in entries:
            if entry.label:
                lines.append(_heading_line(entry.level, _escaped(entry.label)))
                self._under_level = entry.level
        return "".join(f"\n\n{line}\n\n" for line in lines)

    def headings_still_waiting(self) -> str:
        waiting, self._waiting = self._waiting, []
        return self._headings_of_their_own(waiting)


class _PicturesKept:
    """The pictures of a book that are kept: each file of the archive a picture shows, by the name it is saved under.

    They are numbered in the order they first come in the book, and keep the
    ending of the book's own file name, in small letters: `picture-1.png`. A picture shown
    again is the same file. One that the book does not hold, or that cannot
    be unpacked, is not kept, and does not stop the book being read.
    """

    def __init__(self, book: _Book, folder: str):
        self._book = book
        self._folder = folder  # the name of the copy's subfolder
        self.files: dict[str, bytes] = {}  # what is to be saved, by name
        self._names: dict[str, str] = {}  # the name each picture is saved under, by its path in the archive

    def standing_for(self, path: str) -> str:
        """What stands where the picture at this path in the archive was: a link to it, or a comment that it was not kept."""
        if not path:
            return PICTURE_NOT_KEPT
        if path not in self._names:
            try:
                content = self._book.archive.read(path)
            except (KeyError, zipfile.BadZipFile, zlib.error):
                return PICTURE_NOT_KEPT
            name = pictures.name_in_an_epub_copy(len(self._names) + 1, posixpath.splitext(path)[1])
            self._names[path] = name
            self.files[name] = content
        return pictures.link(None, self._folder, self._names[path])


def _strokes_escaped(text: str) -> str:
    return re.sub(r"(?<!\\)\|", r"\\|", text)


def _escaped_at_line_starts(paragraph: str) -> str:
    return "\n".join(_escaped_at_the_start(line) for line in paragraph.split("\n"))


def _cut_at_the_markers(markdown: str) -> list[Page]:
    """Cut the book's Markdown into pages at the lines that stand for printed page markers."""
    marker_line = re.compile(rf"^[ >]*{MARKER_EDGE}(.*?){MARKER_EDGE} *$", re.MULTILINE)
    pages = []
    printed = None
    start = 0
    for found in marker_line.finditer(markdown):
        _add_a_page(pages, markdown[start : found.start()], printed)
        printed = PrintedPage(found.group(1))
        start = found.end()
    _add_a_page(pages, markdown[start:], printed)
    return pages


def _add_a_page(pages: list[Page], text: str, printed: PrintedPage | None) -> None:
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # A web page shows each run of spaces between words as one space.
    text = re.sub(r"(?<=\S) {2,}(?=\S)", " ", text)
    if text or printed is not None:
        pages.append(Page(None, text, printed))


def _is_a_page_break(attributes: dict) -> bool:
    """Whether an element marks where a page of the print edition began, as EPUB 3 or ARIA say."""
    return "pagebreak" in (attributes.get("epub:type") or "").split() or (
        attributes.get("role") == "doc-pagebreak"
    )


def _escaped(text: str) -> str:
    """Text from the book, with the characters Markdown would take for markup made plain.

    A backslash before a character tells Markdown to show it as it is.
    `<` is escaped only before what could begin a tag or a comment.
    """
    text = re.sub(r"([\\*_`])", r"\\\1", text)
    return re.sub(r"<(?=[A-Za-z/!?])", r"\\<", text)


def _escaped_at_the_start(text: str) -> str:
    """A paragraph whose start Markdown would take for a heading, a quotation or a list, made plain."""
    text = re.sub(r"^([#>|])", r"\\\1", text)
    text = re.sub(r"^([-+=])(?= |$)", r"\\\1", text)
    return re.sub(r"^(\d+)([.)])(?= |$)", r"\1\\\2", text)


def _plain_words(text: str) -> list[str]:
    """The words of a block of Markdown that come from the book: no marks, no comments."""
    text = pictures.without_pictures(text)
    return _words(re.sub(r"</?su[pb]>", "", text))


def _claimant(waiting: list[Entry], text: str, heading: int) -> Entry | None:
    """Which of the waiting entries this block of the book is the heading of, if any."""
    words = _plain_words(text)
    for entry in waiting:
        if words and _words(entry.label) == words:
            return entry
    return waiting[-1] if heading else None


def _words(text: str) -> list[str]:
    """The words of a text, in small letters: what two titles must share to be the same title."""
    return re.findall(r"\w+", text.casefold())


def _heading_line(level: int, text: str) -> str:
    # Markdown has six levels of heading; a deeper one is written at the sixth.
    return "#" * min(level, 6) + " " + text
