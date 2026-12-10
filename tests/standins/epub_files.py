"""Small EPUB files, made inside a test.

An EPUB is a ZIP archive of web pages (XHTML), with a few files of its own
that say what is in it: `META-INF/container.xml` names the package file, and
the package file (`content.opf`) lists every part and the order of reading
(its "spine"). The book's contents list is either a web page of its own (the
navigation document of EPUB 3) or an older kind of file (the NCX of EPUB 2).

A test gives the body of each web page, and the contents list as the markup
that goes inside it, so that the shape it tests is there to be read in the
test itself. Nothing here comes from a real book.
"""

import zipfile
from pathlib import Path

XHTML_PAGE = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>{title}</title><style>p {{ margin: 0; }}</style></head>
<body>
{body}
</body>
</html>
"""

CONTAINER = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

PACKAGE = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">urn:uuid:00000000-0000-0000-0000-000000000000</dc:identifier>
    <dc:title>A made-up book</dc:title>
    <dc:language>en</dc:language>
  </metadata>
  <manifest>
{manifest}
  </manifest>
  <spine{toc}>
{spine}
  </spine>
</package>
"""

NCX = """<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head></head>
  <docTitle><text>A made-up book</text></docTitle>
{inside}
</ncx>
"""


def write_epub(
    file: Path,
    chapters: list[tuple[str, str]],
    *,
    nav: str | None = None,
    ncx: str | None = None,
    other_files: dict[str, bytes] | None = None,
    encoding: str = "utf-8",
) -> None:
    """Write a small EPUB at `file`.

    `chapters` are the web pages in the order of reading, each as its file
    name and the markup of its body, such as `("one.xhtml", "<h1>One</h1>")`.
    `nav`, if given, is the markup of the navigation document's body (EPUB 3:
    `<nav epub:type="toc">` with its lists); `ncx`, if given, is what goes
    inside an NCX file after its title (EPUB 2: `<navMap>` and `<pageList>`).
    Both are in the folder `OEBPS`, beside the chapters, so a link in either
    is the chapter's file name. `other_files` are put into the archive as
    they are, by their path in it. `encoding` is how the chapters' text is
    written into the archive ("utf-8-sig" puts a byte-order mark first).
    """
    manifest = []
    spine = []
    files = {}
    for number, (name, body) in enumerate(chapters, start=1):
        manifest.append(
            f'    <item id="c{number}" href="{name}" media-type="application/xhtml+xml"/>'
        )
        spine.append(f'    <itemref idref="c{number}"/>')
        files[f"OEBPS/{name}"] = XHTML_PAGE.format(title=name, body=body).encode(encoding)
    if nav is not None:
        manifest.append(
            '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" '
            'properties="nav"/>'
        )
        files["OEBPS/nav.xhtml"] = XHTML_PAGE.format(title="Contents", body=nav)
    toc = ""
    if ncx is not None:
        manifest.append(
            '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        )
        files["OEBPS/toc.ncx"] = NCX.format(inside=ncx)
        toc = ' toc="ncx"'
    files["META-INF/container.xml"] = CONTAINER
    files["OEBPS/content.opf"] = PACKAGE.format(
        manifest="\n".join(manifest), spine="\n".join(spine), toc=toc
    )

    with zipfile.ZipFile(file, "w") as archive:
        # The first file of every EPUB says what it is, uncompressed.
        archive.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        for name, text in files.items():
            archive.writestr(name, text, compress_type=zipfile.ZIP_DEFLATED)
        for name, content in (other_files or {}).items():
            archive.writestr(name, content, compress_type=zipfile.ZIP_DEFLATED)


def nav_of(*entries: str) -> str:
    """A navigation document's contents list, from its `<li>` entries as markup."""
    return '<nav epub:type="toc"><ol>' + "".join(entries) + "</ol></nav>"
