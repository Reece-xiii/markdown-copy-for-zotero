"""The Zotero reader: the only part of the tool that talks to Zotero.

It asks Zotero's local service, the part of Zotero that answers other programs
on the same computer, and it only ever reads: every request is a GET. It never
opens Zotero's database file.

The answers have the shape of Zotero's web service, version 3. That shape stays
inside this file; the rest of the tool sees `Attachment`, the `Item` it belongs
to, and `Collection`.

An "entry", in this file, is one thing in Zotero's answer, in Zotero's shape.
Zotero calls all of them items: works, attachments and notes alike.
"""

import dataclasses
import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from urllib.request import url2pathname

from mdcopy.problems import Problem
from mdcopy.wording import to

# The local service calls the user's own Zotero library "user 0".
USERS_OWN_LIBRARY = "/api/users/0"

# Zotero can take a while over a large library before it answers.
SECONDS_TO_WAIT = 60
# The whole library in one answer took 33 seconds for 13,000 entries when it
# was tried. A larger library must not be taken for a Zotero that is closed.
SECONDS_TO_WAIT_FOR_THE_WHOLE_LIBRARY = 600

# What a work appeared in: the journal of an article, the book of a chapter.
# Zotero has a differently named field for it in each kind of item.
FIELDS_THAT_NAME_THE_PUBLICATION = (
    "publicationTitle",
    "bookTitle",
    "proceedingsTitle",
    "encyclopediaTitle",
    "dictionaryTitle",
    "websiteTitle",
    "blogTitle",
    "forumTitle",
    "programTitle",
)

# The attachments the tool undertakes to convert, told apart by what Zotero
# says is in the file, and what the tool calls each kind.
FORMATS = {"application/pdf": "pdf", "application/epub+zip": "epub"}


@dataclass(frozen=True)
class Author:
    """One of a work's authors. `family` is the name the work is known by.

    A creator with a single name, such as an institution, has that whole name
    as `family` and no given name.
    """

    family: str
    given: str = ""


@dataclass(frozen=True)
class Item:
    """A work in Zotero. A text field Zotero has nothing for is an empty string.

    For a parentless attachment there is no work in Zotero. Its `Item` holds
    the little the attachment says of itself: a title, tags and collections.
    It has no key, and its link opens the attachment.
    """

    key: str
    link: str  # opens it in Zotero: the item, or the attachment if it is parentless
    citation_key: str
    title: str
    short_title: str  # Zotero's own short title
    authors: tuple[Author, ...]
    year: int | None
    item_type: str  # Zotero's word for the kind of work: "book", "journalArticle"...
    publication: str
    doi: str
    isbn: str
    collections: tuple[str, ...]  # each with the collections it sits in: "Coast / Signals"
    tags: tuple[str, ...]
    abstract: str
    # The version number Zotero gives it, which changes when it does. For a
    # parentless attachment, the attachment's. The number belongs to this
    # one Zotero installation: another computer's Zotero has its own.
    version: int


@dataclass(frozen=True)
class Attachment:
    """A PDF or EPUB file in Zotero, stored or linked, with the work it belongs to."""

    key: str
    item: Item
    file: Path | None  # where Zotero says the file is; it may not be there. None: it names none
    format: str  # "pdf" or "epub"
    # The MD5 checksum Zotero keeps of the file's contents, as 32 letters and
    # digits. Empty where Zotero keeps none.
    checksum: str = ""

    # @property lets this be read like a field, `attachment.parentless`,
    # while being worked out each time from the one place that knows.
    @property
    def parentless(self) -> bool:
        """Whether it has no parent item in Zotero. Then its `item` has no key."""
        return not self.item.key


@dataclass(frozen=True)
class Answering:
    """What one request to Zotero found, for `mdcopy doctor`.

    `running`: something answered at the address. `service_off`: Zotero
    said that its local service is not switched on. `refusal`: what it said
    when it refused for another reason; empty otherwise. Running, with
    neither of the other two, means Zotero answered the request.
    """

    running: bool
    service_off: bool = False
    refusal: str = ""


# What the user does when Zotero's local service is off, in Zotero's own words
# for the setting (seen in Zotero 10 on the reference machine, spec section G).
# Where a refusal may come from an address that is not Zotero's.
TO_CHECK_ITS_ADDRESS = to("check its address", "mdcopy settings zotero_address")

# Two lines, so that the setting's name is not broken where there is room for it.
HOW_TO_SWITCH_THE_SERVICE_ON = (
    to("switch it on", "in Zotero's settings, under Advanced, tick"),
    '"Allow other applications on this computer to communicate with Zotero"',
)


def _says_the_service_is_off(said: str) -> bool:
    """Whether Zotero's refusal says that its local service is not switched on.

    Zotero answers "Local API is not enabled" (spec section G).
    """
    return "not enabled" in said.casefold()


@dataclass(frozen=True)
class Collection:
    key: str
    name: str
    path: str  # the name, with the collections it sits in before it: "Coast / Signals"


# What every request to Zotero is sent through. Python calls it an opener.
# There is one for the whole program, made when the first request is sent.
_the_opener: urllib.request.OpenerDirector | None = None


def _opener() -> urllib.request.OpenerDirector:
    """The one opener every request to Zotero is sent through, made at the first request.

    Zotero is on this computer, so a proxy set up for the internet must not
    be used: an empty ProxyHandler switches proxies off.

    It is made once and not for each reader, because making one is slow on
    Windows: Python reads the computer's whole list of trusted certificates
    for it, about three hundredths of a second, though the tool asks Zotero
    over plain http and never uses them. An opener keeps nothing of the
    requests sent through it, so sharing one changes nothing else.
    """
    # `global` says that the name set below is the one at the top of this
    # file, not a new one that lives only inside this function.
    global _the_opener
    if _the_opener is None:
        _the_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return _the_opener


class ZoteroReader:
    def __init__(self, address: str):
        self.address = address.rstrip("/")
        # Collections already asked for in this run, by key: (name, key of the
        # collection it sits in, or None at the top).
        self._collections: dict[str, tuple[str, str | None]] = {}
        self._every_collection_is_read = False

    def item_with_citation_key(self, citation_key: str) -> Item | None:
        # Zotero searches loosely, so the answer may hold other entries that
        # merely mention the key. Only an exact match counts.
        found = self._get_json(
            f"{USERS_OWN_LIBRARY}/items?q={quote(citation_key)}&qmode=everything"
        )
        for entry in found:
            data = entry["data"]
            if data.get("citationKey") == citation_key:
                return self._item_from(entry)
        return None

    def _item_from(self, entry: dict) -> Item:
        # Zotero leaves a field out of its answer when the field is empty, so
        # every field is asked for with `.get`, which gives a default instead
        # of an error when the name is not there.
        data = entry["data"]
        publication = ""
        for field in FIELDS_THAT_NAME_THE_PUBLICATION:
            publication = publication or data.get(field, "")
        return Item(
            key=entry["key"],
            link=f"zotero://select/library/items/{entry['key']}",
            citation_key=data.get("citationKey", ""),
            title=data.get("title", ""),
            short_title=data.get("shortTitle", ""),
            authors=_authors(data.get("creators", [])),
            year=_year(data.get("date", "")),
            item_type=data.get("itemType", ""),
            publication=publication,
            doi=data.get("DOI", ""),
            isbn=data.get("ISBN", ""),
            collections=tuple(self._collection_path(key) for key in data.get("collections", [])),
            tags=tuple(tag["tag"] for tag in data.get("tags", [])),
            abstract=data.get("abstractNote", ""),
            version=entry.get("version", 0),
        )

    def _collection_path(self, key: str) -> str:
        """A collection's name, with the names of the collections it sits in before it."""
        names: list[str] = []
        current: str | None = key
        while current:
            if current not in self._collections:
                data = self._get_json(f"{USERS_OWN_LIBRARY}/collections/{current}")["data"]
                # For a collection at the top Zotero writes `false` here, not a key.
                self._collections[current] = (data["name"], data.get("parentCollection") or None)
            name, current = self._collections[current]
            names.insert(0, name)
        return " / ".join(names)

    # -- the ways of choosing -------------------------------------------------

    def attachments_of(self, item: Item) -> list[Attachment]:
        """The PDF and EPUB attachments of one work."""
        children = self._get_json(f"{USERS_OWN_LIBRARY}/items/{item.key}/children")
        return [self._attachment_from(entry, item) for entry in children if _in_scope(entry)]

    def collections_called(self, name: str) -> list[Collection]:
        """The collections that go by this name, or by this path such as "Coast / Signals".

        Capital letters and the spaces around a slash do not count. A name can
        occur more than once, under different collections.
        """
        self._read_every_collection()
        wanted = _for_comparing(name)
        found = []
        for key, (own_name, _) in self._collections.items():
            path = self._collection_path(key)
            if wanted in (_for_comparing(own_name), _for_comparing(path)):
                found.append(Collection(key=key, name=own_name, path=path))
        # `key=` tells `sorted` what to sort by: here, each collection's path.
        return sorted(found, key=lambda collection: collection.path)

    def attachments_in(self, collection: Collection) -> list[Attachment]:
        """The PDF and EPUB attachments in a collection and in every collection inside it."""
        self._read_every_collection()
        # The list grows while it is walked: each collection adds the ones that
        # sit in it, and they are walked in their turn.
        keys = [collection.key]
        for key in keys:
            keys.extend(k for k, (_, inside) in self._collections.items() if inside == key)
        entries = []
        for key in keys:
            # Zotero answers with what is in this one collection, not in the
            # collections inside it, and with the attachments of each work.
            entries.extend(self._get_json(f"{USERS_OWN_LIBRARY}/collections/{key}/items"))
        return self._attachments_among(entries, with_their_attachments=True)

    def attachments_with_tag(self, tag: str) -> list[Attachment]:
        """The PDF and EPUB attachments of everything that carries this tag.

        A work that carries it gives all its attachments. An attachment that
        carries it gives itself, whether or not its work carries it too.
        """
        # In Zotero's search a minus sign in front of a tag means "not this
        # tag". A backslash before it says that the tag itself begins with one.
        asked_for = "\\" + tag if tag.startswith("-") else tag
        if "||" in tag or tag.startswith("\\-"):
            # The search reads "||" as "or", and a backslash before a minus
            # sign as nothing at all; no way of writing such a tag gets it
            # through. For one of these the whole library is looked through.
            found = self._whole_library()
        else:
            found = self._get_json(f"{USERS_OWN_LIBRARY}/items?tag={quote(asked_for, safe='')}")
        # Only entries that carry exactly this tag count, as with the citation
        # key: if Zotero ever ignored the request's `tag`, the whole library
        # would come back.
        carrying = [
            entry
            for entry in found
            if any(carried.get("tag") == tag for carried in entry["data"].get("tags", []))
        ]
        return self._attachments_among(carrying, with_their_attachments=False)

    def every_attachment(self) -> list[Attachment]:
        """Every PDF and EPUB attachment in the library."""
        return self._attachments_among(self._whole_library(), with_their_attachments=True)

    def _whole_library(self) -> list[dict]:
        """Every entry in the library, in one answer.

        Zotero can take a good while over it: 33 seconds for 13,000 entries
        when it was tried, most of them the highlights and comments the user
        had made in PDFs.
        """
        return json.loads(
            self._get(f"{USERS_OWN_LIBRARY}/items", wait=SECONDS_TO_WAIT_FOR_THE_WHOLE_LIBRARY)
        )

    def _read_every_collection(self) -> None:
        if not self._every_collection_is_read:
            for entry in self._get_json(f"{USERS_OWN_LIBRARY}/collections"):
                data = entry["data"]
                self._collections[entry["key"]] = (
                    data["name"],
                    data.get("parentCollection") or None,
                )
            self._every_collection_is_read = True

    def _attachments_among(
        self, entries: list[dict], *, with_their_attachments: bool
    ) -> list[Attachment]:
        """The PDF and EPUB attachments that these entries of Zotero's lead to, each once.

        An attachment leads to itself. A work leads to the attachments that
        belong to it: `with_their_attachments` says that Zotero sent those
        along as entries of their own, so they need not be asked for. A note
        leads nowhere.
        """
        by_key = {entry["key"]: entry for entry in entries}
        works: dict[str, Item | None] = {}  # the parent items met so far, by key
        found: dict[str, Attachment] = {}  # by attachment key, in the order met
        for entry in entries:
            kind = entry["data"].get("itemType")
            if kind in ("note", "annotation"):
                continue
            if kind == "attachment":
                candidates = [entry]
            elif with_their_attachments:
                continue
            else:
                candidates = self._get_json(f"{USERS_OWN_LIBRARY}/items/{entry['key']}/children")
            for candidate in candidates:
                key = candidate["key"]
                if key in found or not _in_scope(candidate):
                    continue
                parent_key = candidate["data"].get("parentItem")
                if not parent_key:
                    found[key] = self._parentless_attachment_from(candidate)
                    continue
                if parent_key not in works:
                    parent = by_key.get(parent_key) or self._get_json(
                        f"{USERS_OWN_LIBRARY}/items/{parent_key}"
                    )
                    # None stands for a work that is in Zotero's bin.
                    works[parent_key] = None if _in_the_bin(parent) else self._item_from(parent)
                work = works[parent_key]
                if work is not None:
                    found[key] = self._attachment_from(candidate, work)
        return list(found.values())

    def _attachment_from(self, entry: dict, item: Item) -> Attachment:
        return Attachment(
            key=entry["key"],
            item=item,
            file=self._file_of(entry["key"]),
            format=FORMATS[entry["data"]["contentType"]],
            checksum=entry["data"].get("md5") or "",
        )

    def _parentless_attachment_from(self, entry: dict) -> Attachment:
        # What the attachment says of itself, read as a work would be: its
        # title, tags and collections, and a link that opens it. `replace`
        # gives a copy of the record with these two fields changed: an
        # attachment is not a work, so it has no item key and no kind of work.
        itself = dataclasses.replace(self._item_from(entry), key="", item_type="")
        return self._attachment_from(entry, itself)

    def _file_of(self, attachment_key: str) -> Path | None:
        # Zotero answers with the file's place written as a file: address, for
        # example file:///C:/Users/... or, on a network share, file://server/...
        # url2pathname turns what follows "file:" back into a path on this
        # computer, undoing the web-style escapes (%20 for a space) exactly once.
        address = self._get(f"{USERS_OWN_LIBRARY}/items/{attachment_key}/file/view/url").strip()
        # For an attachment whose record in Zotero names no file, Zotero's
        # published source gives back no address at all.
        if not address.startswith("file:"):
            return None
        return Path(url2pathname(address.removeprefix("file:")))

    def whether_it_answers(self) -> "Answering":
        """Whether Zotero is running at the address, and whether its local service is switched on.

        One small reading request, for `mdcopy doctor`. It never raises a
        Problem: what it found is in what it gives back.
        """
        try:
            request = urllib.request.Request(
                self.address + f"{USERS_OWN_LIBRARY}/collections?limit=1", method="GET"
            )
            with _opener().open(request, timeout=SECONDS_TO_WAIT) as answer:
                answer.read()
            return Answering(running=True)
        except urllib.error.HTTPError as refusal:
            said = refusal.read().decode("utf-8", errors="replace").strip()
            if _says_the_service_is_off(said):
                return Answering(running=True, service_off=True)
            return Answering(running=True, refusal=f"{refusal.code}: {said}")
        except (OSError, http.client.HTTPException):
            return Answering(running=False)

    def _get_json(self, path: str):
        return json.loads(self._get(path))

    def _get(self, path: str, wait: int = SECONDS_TO_WAIT) -> str:
        # `from None`, below, tells Python not to attach its own error to the
        # Problem; the plain message is all the user should see.
        try:
            request = urllib.request.Request(self.address + path, method="GET")
            with _opener().open(request, timeout=wait) as answer:
                return answer.read().decode("utf-8")
        except urllib.error.HTTPError as refusal:
            # Zotero is there but said no. The usual cause is that its local
            # service has not been switched on, which is how Zotero ships.
            said = refusal.read().decode("utf-8", errors="replace").strip()
            if _says_the_service_is_off(said):
                raise Problem(
                    "Zotero's local service is switched off.\n"
                    + "\n".join(f"  {line}" for line in HOW_TO_SWITCH_THE_SERVICE_ON)
                ) from None
            raise Problem(
                f"Zotero refused the request ({refusal.code}: {said}).\n  {TO_CHECK_ITS_ADDRESS}"
            ) from None
        except (OSError, http.client.HTTPException):
            # Nothing is listening at the address, or it stopped answering.
            raise Problem(
                f"Zotero does not answer at {self.address}.\n  "
                + to("put it right", "open Zotero, then run the command again")
            ) from None


def _in_scope(entry: dict) -> bool:
    """Whether this entry is an attachment the tool undertakes to convert.

    A PDF or an EPUB, whether Zotero stores the file or links to it. A PDF
    saved from the web counts: it is told by what is in the file, not by how it
    arrived. A web snapshot is a web page, and a link to a web address has no
    file at all, whatever it points at.
    """
    data = entry["data"]
    return (
        data.get("itemType") == "attachment"
        and data.get("contentType") in FORMATS
        and data.get("linkMode") != "linked_url"
        and not _in_the_bin(entry)
    )


def _in_the_bin(entry: dict) -> bool:
    """Whether Zotero marks this entry as being in its bin. What is in the bin counts as gone.

    Zotero's lists leave out what is in the bin, and what belongs to a work
    that is (read in the published source of Zotero 10's local service, not
    tried). An entry asked for by its own key is still given, so the tool
    looks at the mark as well.
    """
    return bool(entry["data"].get("deleted"))


def _for_comparing(name_or_path: str) -> str:
    """A collection's name or path in the one form in which two are compared."""
    return " / ".join(part.strip().casefold() for part in name_or_path.split("/"))


def _authors(creators: list[dict]) -> tuple[Author, ...]:
    """The creators that count as the work's authors, in Zotero's order.

    Zotero lists everyone who had a hand in a work: authors, editors,
    translators and more. The authors are the ones it calls "author". A work
    with none, such as an edited volume, is known by its editors: then the
    creators of the same kind as the first one listed count.
    """
    chosen = [creator for creator in creators if creator.get("creatorType") == "author"]
    if not chosen and creators:
        first_kind = creators[0].get("creatorType")
        chosen = [creator for creator in creators if creator.get("creatorType") == first_kind]
    authors = []
    for creator in chosen:
        family = (creator.get("lastName") or creator.get("name") or "").strip()
        given = (creator.get("firstName") or "").strip()
        if not family:  # a single name typed into the first-name box
            family, given = given, ""
        if family:
            authors.append(Author(family=family, given=given))
    return tuple(authors)


def _year(date: str) -> int | None:
    """The year in a date as the user typed it into Zotero: the first run of exactly four digits."""
    found = re.search(r"(?<!\d)\d{4}(?!\d)", date)
    return int(found.group()) if found else None
