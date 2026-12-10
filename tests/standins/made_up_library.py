"""A made-up Zotero library and the hand-written pages of its PDFs.

Nothing here comes from a real library, a real book or a model. The items have
the shape Zotero's local service gives (spec section G), cut down to the fields
the tool reads.
"""

from mdcopy.engine import PageResult, RunningText


def creator(given_name: str, family_name: str, creator_type: str = "author") -> dict:
    """One creator of an item, in Zotero's shape: an author unless another type is given.

    Zotero's other types include "editor", "translator" and "seriesEditor".
    """
    return {"creatorType": creator_type, "firstName": given_name, "lastName": family_name}


def _item(
    key: str, citation_key: str, title: str, family_name: str, year: str, **other_fields
) -> dict:
    """An item in Zotero's shape. Zotero leaves out a field that is empty, and so does this.

    `**other_fields` takes any further fields by name, as in `ISBN="..."`; they
    go into the item's data as they are.
    """
    return {
        "key": key,
        "version": 41,
        "library": {"type": "user", "id": 0, "name": "My Library"},
        "data": {
            "key": key,
            "version": 41,
            "itemType": "book",
            "title": title,
            "creators": [creator("Ada", family_name)],
            "date": year,
            "citationKey": citation_key,
            "tags": [],
            "collections": [],
            **other_fields,
        },
    }


def _collection(key: str, name: str, inside: str | bool = False) -> dict:
    """A collection in Zotero's shape. `inside` is the key of the collection it sits in.

    For a collection at the top, Zotero writes `false` there, not nothing.
    """
    return {
        "key": key,
        "version": 7,
        "library": {"type": "user", "id": 0, "name": "My Library"},
        "data": {"key": key, "version": 7, "name": name, "parentCollection": inside, "relations": {}},
    }


def _attachment(
    key: str,
    parent: str | None,
    content_type: str,
    filename: str,
    link_mode: str = "imported_file",
    title: str | None = None,
    tags: tuple[str, ...] = (),
    collections: tuple[str, ...] = (),
) -> dict:
    """An attachment in Zotero's shape. `parent` is the key of its item, or None if it has none.

    Only an attachment with no parent item can sit in a collection; Zotero
    gives it a list of collections and no parent's key.
    """
    data = {
        "key": key,
        "version": 42,
        "itemType": "attachment",
        "linkMode": link_mode,
        "title": title or filename,
        "contentType": content_type,
        "filename": filename,
        "md5": "0123456789abcdef0123456789abcdef",
        "mtime": 1764800000000,
        "tags": [{"tag": tag} for tag in tags],
    }
    if parent is None:
        data["collections"] = list(collections)
    else:
        data["parentItem"] = parent
    return {
        "key": key,
        "version": 42,
        "library": {"type": "user", "id": 0, "name": "My Library"},
        "data": data,
    }


def _web_link(key: str, parent: str, address: str) -> dict:
    """A link to a web address, attached to an item. It has no file at all."""
    return {
        "key": key,
        "version": 42,
        "library": {"type": "user", "id": 0, "name": "My Library"},
        "data": {
            "key": key,
            "version": 42,
            "parentItem": parent,
            "itemType": "attachment",
            "linkMode": "linked_url",
            "title": "Publisher's page",
            "url": address,
            # Zotero can record what a link points at; it is still only a link.
            "contentType": "application/pdf",
            "tags": [],
        },
    }


def _note(key: str, parent: str | None, tags: tuple[str, ...] = ()) -> dict:
    """A note in Zotero's shape: an entry of Zotero's that is neither a work nor a file."""
    data = {
        "key": key,
        "version": 42,
        "itemType": "note",
        "note": "<p>A made-up note.</p>",
        "tags": [{"tag": tag} for tag in tags],
    }
    if parent is None:
        data["collections"] = []
    else:
        data["parentItem"] = parent
    return {
        "key": key,
        "version": 42,
        "library": {"type": "user", "id": 0, "name": "My Library"},
        "data": data,
    }


# A book with one PDF. Its title holds characters Windows forbids in a file name.
ALMANAC_ITEM_KEY = "TDE2ALMN"
ALMANAC_ATTACHMENT_KEY = "PDF7TDEA"
ALMANAC_CITATION_KEY = "marlowe1987"
ALMANAC_TITLE = "The Tidewater Almanac: Notes on a Made-up Coast?"
ALMANAC_PDF = "Marlowe - 1987 - The Tidewater Almanac.pdf"

# A second book whose citation key begins with the first one's. Its PDF was
# saved from the web, and has an awkward but legal file name.
SALT_ITEM_KEY = "SALT3MRS"
SALT_ATTACHMENT_KEY = "PDF8SALT"
SALT_CITATION_KEY = "marlowe1987b"
SALT_TITLE = "Salt Marsh Ledgers"
SALT_PDF = "Marlowe - 1987 - Salt Marsh Ledgers 100%20.pdf"

# An item whose only attachment is a web snapshot.
FERRY_ITEM_KEY = "FERRY4NP"
FERRY_SNAPSHOT_KEY = "HTML5SNP"
FERRY_CITATION_KEY = "quill2003"

# An item whose PDF is a linked file that has since been moved away. Zotero
# still says where the file should be; nothing is there.
HERON_ITEM_KEY = "HERN6GNE"
HERON_ATTACHMENT_KEY = "PDF9GNEH"
HERON_CITATION_KEY = "quill2011"
HERON_PDF = "Quill - 2011 - Herons of the Estuary.pdf"

# A journal article by two authors, with every field the metadata header draws
# on: a short title, a journal, a DOI, tags, two collections and an abstract.
LIGHTS_ITEM_KEY = "LGHT5ART"
LIGHTS_ATTACHMENT_KEY = "PDF4LGHT"
LIGHTS_CITATION_KEY = "okaforSignalsTheirKeepers2014"
LIGHTS_TITLE = "Signals and Their Keepers: A Study of Harbour Lights"
LIGHTS_PDF = "Okafor and Lindqvist - 2014 - Harbour Lights.pdf"
# An abstract with everything that could break a header written carelessly: a
# colon, quotation marks, a new line, a line of three dashes (which is how a
# header ends), and the invisible "line separator" that text copied out of a
# PDF sometimes carries (written here as \u2028).
LIGHTS_ABSTRACT = (
    'Who kept the harbour lights, and how: a study of "keepers" and their ledgers.\n'
    "---\n"
    "The second paragraph has a line separator\u2028in the middle of it."
)

# A book in the collection "Coast" with everything an item can have attached:
# a stored PDF, a second PDF that is a linked file, an EPUB, a web snapshot, a
# link to a web address, and a note. It carries the tag "tides".
PILOT_ITEM_KEY = "PILT7HBK"
PILOT_CITATION_KEY = "nettle1999"
PILOT_PDF_KEY = "PDF3PILT"
PILOT_PDF = "Nettle - 1999 - The Pilot's Handbook.pdf"
PILOT_SCAN_KEY = "PDF5SCAN"
PILOT_SCAN_PDF = "pilots-handbook-library-scan.pdf"
PILOT_EPUB_KEY = "EPUB6PLT"
PILOT_EPUB = "Nettle - 1999 - The Pilot's Handbook.epub"
PILOT_SNAPSHOT_KEY = "HTML7PLT"
PILOT_LINK_KEY = "LINK8PLT"
PILOT_NOTE_KEY = "NOTE9PLT"

# A book in "Fog signals", which sits inside "Signals", which sits inside "Coast".
FOG_ITEM_KEY = "FOGB8BLS"
FOG_ATTACHMENT_KEY = "PDF6FOGB"
FOG_CITATION_KEY = "brine2001"
FOG_PDF = "Brine - 2001 - Fog Bells.pdf"

# A book in the other collection called "Signals", the one inside "Harbour".
# The book does not carry the tag "tides"; its PDF does.
BUOY_ITEM_KEY = "BUOY9MRK"
BUOY_ATTACHMENT_KEY = "PDF1BUOY"
BUOY_CITATION_KEY = "sedge2016"
BUOY_PDF = "Sedge - 2016 - Buoys and Marks.pdf"

# A PDF with no parent item: dropped into Zotero by itself. It sits in the
# collection "Harbour" and carries the tag "tides".
LOOSE_ATTACHMENT_KEY = "PDF2LOOS"
LOOSE_TITLE = "Tide Tables: A Loose Scan"
LOOSE_PDF = "scan0042.pdf"

# A note with no parent item that carries the tag "tides". It is not a work
# and has no file.
LOOSE_NOTE_KEY = "NOTE4TDS"

# Collections. "Signals" sits inside "Coast", and "Fog signals" inside that
# "Signals". A second collection called "Signals" sits inside "Harbour".
COAST_COLLECTION_KEY = "COLL1CST"
SIGNALS_COLLECTION_KEY = "COLL2SIG"
TO_READ_COLLECTION_KEY = "COLL3RDG"
FOG_COLLECTION_KEY = "COLL4FOG"
HARBOUR_COLLECTION_KEY = "COLL5HRB"
HARBOUR_SIGNALS_COLLECTION_KEY = "COLL6SIG"
COLLECTIONS = [
    _collection(COAST_COLLECTION_KEY, "Coast"),
    _collection(SIGNALS_COLLECTION_KEY, "Signals", inside=COAST_COLLECTION_KEY),
    _collection(TO_READ_COLLECTION_KEY, "To read"),
    _collection(FOG_COLLECTION_KEY, "Fog signals", inside=SIGNALS_COLLECTION_KEY),
    _collection(HARBOUR_COLLECTION_KEY, "Harbour"),
    _collection(HARBOUR_SIGNALS_COLLECTION_KEY, "Signals", inside=HARBOUR_COLLECTION_KEY),
]

# The order is the order of Zotero's answers. A search for the first book's
# citation key meets two entries that only mention it before the book itself:
# the look-alike, and an attachment. Zotero 10 was seen to answer like that.
ITEMS = [
    _item(SALT_ITEM_KEY, SALT_CITATION_KEY, SALT_TITLE, "Marlowe", "1987"),
    _attachment(
        SALT_ATTACHMENT_KEY, SALT_ITEM_KEY, "application/pdf", SALT_PDF, link_mode="imported_url"
    ),
    _attachment(
        ALMANAC_ATTACHMENT_KEY,
        ALMANAC_ITEM_KEY,
        "application/pdf",
        ALMANAC_PDF,
        title="Full text of marlowe1987",
    ),
    _item(
        ALMANAC_ITEM_KEY,
        ALMANAC_CITATION_KEY,
        ALMANAC_TITLE,
        "Marlowe",
        "1987",
        ISBN="978-0-0000-0000-2",
    ),
    _item(FERRY_ITEM_KEY, FERRY_CITATION_KEY, "Ferry Timetables of the Estuary", "Quill", "2003"),
    _attachment(
        FERRY_SNAPSHOT_KEY, FERRY_ITEM_KEY, "text/html", "timetables.html", link_mode="imported_url"
    ),
    _item(HERON_ITEM_KEY, HERON_CITATION_KEY, "Herons of the Estuary", "Quill", "2011"),
    _attachment(
        HERON_ATTACHMENT_KEY, HERON_ITEM_KEY, "application/pdf", HERON_PDF, link_mode="linked_file"
    ),
    _item(
        LIGHTS_ITEM_KEY,
        LIGHTS_CITATION_KEY,
        LIGHTS_TITLE,
        "Okafor",
        "2014-03-01",
        itemType="journalArticle",
        creators=[creator("Ines", "Okafor"), creator("Tove", "Lindqvist")],
        shortTitle="Harbour Lights",
        publicationTitle="Journal of Made-up Coasts",
        DOI="10.5555/jmc.2014.0042",
        abstractNote=LIGHTS_ABSTRACT,
        # Zotero marks a tag it added by itself with a type; one the user typed has none.
        tags=[{"tag": "lighthouses"}, {"tag": "signals", "type": 1}],
        collections=[SIGNALS_COLLECTION_KEY, TO_READ_COLLECTION_KEY],
    ),
    _attachment(LIGHTS_ATTACHMENT_KEY, LIGHTS_ITEM_KEY, "application/pdf", LIGHTS_PDF),
    _item(
        PILOT_ITEM_KEY,
        PILOT_CITATION_KEY,
        "The Pilot's Handbook",
        "Nettle",
        "1999",
        tags=[{"tag": "tides"}],
        collections=[COAST_COLLECTION_KEY],
    ),
    _attachment(PILOT_PDF_KEY, PILOT_ITEM_KEY, "application/pdf", PILOT_PDF),
    _attachment(
        PILOT_SCAN_KEY, PILOT_ITEM_KEY, "application/pdf", PILOT_SCAN_PDF, link_mode="linked_file"
    ),
    _attachment(PILOT_EPUB_KEY, PILOT_ITEM_KEY, "application/epub+zip", PILOT_EPUB),
    _attachment(
        PILOT_SNAPSHOT_KEY, PILOT_ITEM_KEY, "text/html", "handbook.html", link_mode="imported_url"
    ),
    _web_link(PILOT_LINK_KEY, PILOT_ITEM_KEY, "https://example.org/pilots-handbook.pdf"),
    _note(PILOT_NOTE_KEY, PILOT_ITEM_KEY),
    _item(
        FOG_ITEM_KEY,
        FOG_CITATION_KEY,
        "Fog Bells",
        "Brine",
        "2001",
        collections=[FOG_COLLECTION_KEY],
    ),
    _attachment(FOG_ATTACHMENT_KEY, FOG_ITEM_KEY, "application/pdf", FOG_PDF),
    _item(
        BUOY_ITEM_KEY,
        BUOY_CITATION_KEY,
        "Buoys and Marks",
        "Sedge",
        "2016",
        collections=[HARBOUR_SIGNALS_COLLECTION_KEY],
    ),
    _attachment(
        BUOY_ATTACHMENT_KEY, BUOY_ITEM_KEY, "application/pdf", BUOY_PDF, tags=("tides",)
    ),
    _attachment(
        LOOSE_ATTACHMENT_KEY,
        None,
        "application/pdf",
        LOOSE_PDF,
        title=LOOSE_TITLE,
        tags=("tides",),
        collections=(HARBOUR_COLLECTION_KEY,),
    ),
    _note(LOOSE_NOTE_KEY, None, tags=("tides",)),
]

# The attachments whose file exists, and what it is called.
PDF_FILES = {
    ALMANAC_ATTACHMENT_KEY: ALMANAC_PDF,
    SALT_ATTACHMENT_KEY: SALT_PDF,
    LIGHTS_ATTACHMENT_KEY: LIGHTS_PDF,
    PILOT_PDF_KEY: PILOT_PDF,
    PILOT_SCAN_KEY: PILOT_SCAN_PDF,
    FOG_ATTACHMENT_KEY: FOG_PDF,
    BUOY_ATTACHMENT_KEY: BUOY_PDF,
    LOOSE_ATTACHMENT_KEY: LOOSE_PDF,
}

# The same for the files that are not PDFs. The web link has no file.
OTHER_FILES = {
    PILOT_EPUB_KEY: PILOT_EPUB,
    PILOT_SNAPSHOT_KEY: "handbook.html",
    FERRY_SNAPSHOT_KEY: "timetables.html",
}

# Every attachment in the made-up library that the tool undertakes to convert:
# the PDFs and the EPUB, stored or linked, the one with no parent item included.
ATTACHMENTS_IN_SCOPE = {
    ALMANAC_ATTACHMENT_KEY,
    SALT_ATTACHMENT_KEY,
    HERON_ATTACHMENT_KEY,
    LIGHTS_ATTACHMENT_KEY,
    PILOT_PDF_KEY,
    PILOT_SCAN_KEY,
    PILOT_EPUB_KEY,
    FOG_ATTACHMENT_KEY,
    BUOY_ATTACHMENT_KEY,
    LOOSE_ATTACHMENT_KEY,
}

# The attachments whose file Zotero names but which is not there.
MISSING_PDF_FILES = {
    HERON_ATTACHMENT_KEY: HERON_PDF,
}

ALMANAC_RUNNING_HEADER = "MARLOWE · THE FERRY"
ALMANAC_RUNNING_FOOTER = "12"

ALMANAC_PAGES = [
    PageResult(
        physical_page=1,
        body="# The Tidewater Almanac\n\nNotes on a made-up coast",
    ),
    PageResult(
        physical_page=2,
        body=(
            "## 1. The Ferry\n\n"
            "The ferry at Saltmarsh ran twice a day until the winter of the long tide. "
            "Nobody on the quay could say who had first kept its ledger."
        ),
        running_text=(RunningText("footer", ALMANAC_RUNNING_FOOTER),),
    ),
    PageResult(
        physical_page=3,
        body=(
            "The ledger gives the crossings in pencil and the weather in ink.\n\n"
            "On the last page somebody has drawn a heron."
        ),
        running_text=(RunningText("header", ALMANAC_RUNNING_HEADER),),
    ),
]

SALT_PAGES = [
    PageResult(physical_page=1, body="# Salt Marsh Ledgers\n\nThe marsh keeps its own accounts."),
    # A page that begins with an indented block. In Markdown the four spaces
    # are what make it a block of code, so they must survive.
    PageResult(
        physical_page=2,
        body="    crossing   fare\n    morning    two pence\n\nThe table is in the ferryman's hand.\n",
    ),
]

LIGHTS_PAGES = [
    PageResult(
        physical_page=1,
        body=(
            "# Signals and Their Keepers\n\n"
            "Every harbour light on this coast had a keeper, and every keeper a ledger."
        ),
    ),
    PageResult(
        physical_page=2,
        body="The keepers wrote down each lamp they lit, and each night the oil ran short.",
    ),
]

PILOT_PAGES = [
    PageResult(physical_page=1, body="# The Pilot's Handbook\n\nFor those who bring ships in."),
    PageResult(physical_page=2, body="A pilot learns the bar before the chart."),
]

# The library's scan of the same book: the same work, read from another file.
PILOT_SCAN_PAGES = [
    PageResult(physical_page=1, body="# THE PILOT'S HANDBOOK\n\nStamped: Saltmarsh Reading Room."),
]

FOG_PAGES = [
    PageResult(physical_page=1, body="# Fog Bells\n\nA bell is rung when the lamp cannot be seen."),
]

BUOY_PAGES = [
    PageResult(physical_page=1, body="# Buoys and Marks\n\nRed to port on the way in."),
]

LOOSE_PAGES = [
    PageResult(physical_page=1, body="High water at Saltmarsh, by the day of the month."),
]

# The hand-written page results of each PDF, by the PDF's file name.
PAGES_BY_PDF = {
    ALMANAC_PDF: ALMANAC_PAGES,
    SALT_PDF: SALT_PAGES,
    LIGHTS_PDF: LIGHTS_PAGES,
    PILOT_PDF: PILOT_PAGES,
    PILOT_SCAN_PDF: PILOT_SCAN_PAGES,
    FOG_PDF: FOG_PAGES,
    BUOY_PDF: BUOY_PAGES,
    LOOSE_PDF: LOOSE_PAGES,
}
