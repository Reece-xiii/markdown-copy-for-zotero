"""What stands at a picture's place in a copy (spec section C, item 5, section H and CH-52).

Where a picture is kept, an ordinary Markdown picture link into the copy's
own subfolder, whose text names the physical page; where it was left out, a
one-line comment that names the physical page. A copy of an EPUB has no
physical pages, so there the link's text and the comment name none. The
words inside a picture are not read, either way. This is the one place that
says how a link and a comment are written, for both channels.

In a PDF's copy the engine writes a place for each picture in a page's body
(`engine.place_of_a_picture`), and `put_in_place` puts what belongs there.

The subfolder is named as the copy is, without ".md" (`library.pictures_folder_of`).
"""

import re

from mdcopy.engine import Picture, place_of_a_picture


def put_in_place(
    physical_page: int, body: str, pictures: tuple[Picture, ...], keep_in: str | None
) -> tuple[str, dict[str, bytes]]:
    """A PDF page's body with what belongs at each picture's place, and the pictures to be saved, by file name.

    `keep_in` is the name of the copy's subfolder where pictures are kept;
    None where they are left out. A picture the engine gave no image for is
    left out all the same.
    """
    kept = {}
    for picture in pictures:
        place = place_of_a_picture(picture.number)
        if place not in body:
            continue  # the engine wrote no place for it: there is nowhere to link it
        if keep_in is not None and picture.image is not None:
            name = name_in_a_pdf_copy(physical_page, picture.number, picture.file_type)
            kept[name] = picture.image
            standing = link(physical_page, keep_in, name)
        else:
            standing = not_kept(physical_page)
        body = body.replace(place, standing)
    return body, kept


def name_in_a_pdf_copy(physical_page: int, number: int, file_type: str) -> str:
    """The file name of picture `number` of a physical page: `page-12-picture-1.jpeg`."""
    return f"page-{physical_page}-picture-{number}.{file_type}"


def name_in_an_epub_copy(number: int, ending: str) -> str:
    """The file name of an EPUB's picture `number`, in the order the book first shows it: `picture-1.png`.

    `ending` is the ending of the book's own file, its dot included, or empty.
    """
    return f"picture-{number}{ending.lower()}"


# The names the two functions above give, and no others.
_THE_TOOLS_NAME = re.compile(r"(page-\d+-picture-\d+\.\w+|picture-\d+(\.\w+)?)")


def is_the_tools(file_name: str) -> bool:
    """Whether a file in a copy's subfolder has a name the tool gives a picture.

    Only such a file is ever removed from a subfolder: anything else in it was
    put there by somebody else, and the tool leaves it alone (spec SQ-35).
    """
    return _THE_TOOLS_NAME.fullmatch(file_name) is not None


def link(physical_page: int | None, folder: str, name: str) -> str:
    """An ordinary Markdown picture link to a file in the copy's subfolder.

    `physical_page` is None in a copy of an EPUB. The way to the file is in
    angle brackets, which Markdown allows for one with spaces in it, as the
    subfolder's name has.
    """
    text = "Picture" if physical_page is None else f"Picture on physical page {physical_page}"
    return f"![{text}](<{folder}/{name}>)"


def not_kept(physical_page: int | None) -> str:
    """The comment where a picture was left out. `physical_page` is None in a copy of an EPUB."""
    if physical_page is None:
        return "<!-- Picture: not kept -->"
    return f"<!-- Picture on physical page {physical_page}: not kept -->"


# Every link and comment the two functions above write.
_LINK_OR_COMMENT = re.compile(r"!\[Picture[^\]]*\]\(<[^>]*>\)|<!-- Picture[^>]*: not kept -->")


def without_pictures(text: str) -> str:
    """The text with every picture's link or comment taken out."""
    return _LINK_OR_COMMENT.sub("", text)
