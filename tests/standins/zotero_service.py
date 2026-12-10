"""A stand-in for Zotero's local service.

It is a real web service on this computer, on a port the operating system picks,
so the tool reaches it exactly as it reaches Zotero: at the address in the
settings. It answers the few requests the Zotero reader makes, in the shape of
Zotero's web service, version 3 (spec section G), and it writes down every
request it receives so a test can check that only reading requests were sent.

The answers it gives were compared with Zotero 10's on 5 December 2026: the
search by words, an item's children, a file's location (which Zotero also gives
for a linked file that is no longer there), a missing item, and one collection
asked for by its key.

The answers added for choosing by collection, by tag and everything were
compared with Zotero 10's on the same day, with nine reading requests: a list
comes whole unless a limit is given; a collection's items come with the
attachments that belong to them, but without the items of the collections
inside it; `tag` keeps the entries that carry exactly that tag, capital letters
included; and Zotero refuses to say where the file of a web link is.

Three things come from the published source of Zotero's local service and from
the documentation of its web service, because the library they were checked
against has no case of them: a tag that begins with a minus sign means "not
this tag" unless a backslash stands before it; `||` in a tag search means "or";
and an attachment with no parent item has a list of collections and no parent's
key.

How it answers about Zotero's bin also comes from that source (the 10.0
branch, read on 5 December 2026) and was not tried on a real Zotero. Every
list leaves out an entry that is in the bin, and with it the attachments and
notes that belong to it: the whole library, a search, a collection's items
and an item's children. An entry asked for by its own key is still given. A
test puts an entry in the bin by setting `deleted` in its data, which is how
Zotero's web service marks one.

Because that was read and not seen, a test can also set
`lists_leave_the_bin_out` to False: the stand-in then answers as a Zotero
would whose lists still hold what is in the bin, each entry with its mark.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ITEMS_PATH = "/api/users/0/items"
COLLECTIONS_PATH = "/api/users/0/collections"


class StandInZotero:
    def __init__(
        self,
        items: list[dict],
        collections: list[dict],
        files: dict[str, Path | None],
        switched_off: bool = False,
    ):
        """`items` and `collections` are in Zotero's shape; `files` maps an attachment key to its file.

        `switched_off` makes the service answer as Zotero does when its local
        service has not been allowed in Zotero's settings.
        """
        self.items = items
        self.collections = collections
        self.files = files
        self.switched_off = switched_off
        self.lists_leave_the_bin_out = True
        self.requests: list[tuple[str, str]] = []  # (method, path with query)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> str:
        assert self._server is not None, "the stand-in service has not been started"
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> "StandInZotero":
        # Python's web server makes a new Handler for every request, and inside
        # the Handler `self` is that Handler. `service` keeps hold of this
        # stand-in so the Handler can reach its library and its record.
        service = self

        class Handler(BaseHTTPRequestHandler):
            # The server calls do_GET for a GET request, do_POST for a POST, and so on.
            def do_GET(self):
                service.requests.append(("GET", self.path))
                status, content_type, body = service._answer(self.path)
                self._send(status, content_type, body)

            def _not_a_reading_request(self):
                # Recorded so that a test can see it; the real Zotero might act on it.
                service.requests.append((self.command, self.path))
                self._send(405, "text/plain", "Method not allowed")

            # Four names for the one method above: every kind of request that
            # would change something is handled the same way.
            do_POST = do_PUT = do_PATCH = do_DELETE = _not_a_reading_request

            def _send(self, status: int, content_type: str, body: str):
                data = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", f"{content_type}; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Zotero-API-Version", "3")
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):  # keep test output quiet
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        # The short interval is how often the service checks whether to stop,
        # so that stopping it does not hold each test up.
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    # -- answers -----------------------------------------------------------

    def _answer(self, path_and_query: str) -> tuple[int, str, str]:
        if self.switched_off:
            return 403, "text/plain", "Local API is not enabled"

        url = urlsplit(path_and_query)
        query = parse_qs(url.query)
        path = url.path.rstrip("/")

        if path == ITEMS_PATH:
            found = self._not_in_the_bin()
            if "q" in query:
                found = [item for item in found if _mentions(item, query["q"][0])]
            for wanted in query.get("tag", []):
                found = [item for item in found if _meets_the_tag_search(item, wanted)]
            return 200, "application/json", json.dumps(found)

        if path.startswith(ITEMS_PATH + "/"):
            key, _, rest = path[len(ITEMS_PATH) + 1 :].partition("/")
            if rest == "children":
                # Zotero answers with an empty list for an item it does not have.
                children = [
                    i for i in self._not_in_the_bin() if i["data"].get("parentItem") == key
                ]
                return 200, "application/json", json.dumps(children)
            item = next((item for item in self.items if item["key"] == key), None)
            if item is None:
                return 404, "text/plain", "Not found"
            if rest == "":
                return 200, "application/json", json.dumps(item)
            if rest == "file/view/url":
                if item["data"].get("linkMode") == "linked_url":
                    return 400, "text/plain", f"Not a file attachment: {key}"
                if key in self.files:
                    # None stands for an attachment whose record in Zotero names
                    # no file. Zotero's published source then gives back no
                    # address; what exactly it sends in its place was not seen.
                    file = self.files[key]
                    return 200, "text/plain", file.as_uri() if file else ""

        if path == COLLECTIONS_PATH:
            return 200, "application/json", json.dumps(self.collections)

        if path.startswith(COLLECTIONS_PATH + "/"):
            key, _, rest = path[len(COLLECTIONS_PATH) + 1 :].partition("/")
            collection = next((c for c in self.collections if c["key"] == key), None)
            if collection is not None and rest == "":
                return 200, "application/json", json.dumps(collection)
            if collection is not None and rest == "items":
                # The entries in this collection itself, and what belongs to them.
                inside = {i["key"] for i in self.items if key in i["data"].get("collections", [])}
                found = [
                    item
                    for item in self._not_in_the_bin()
                    if item["key"] in inside or item["data"].get("parentItem") in inside
                ]
                return 200, "application/json", json.dumps(found)

        return 404, "text/plain", "Not found"

    def _not_in_the_bin(self) -> list[dict]:
        """Every entry that is not in Zotero's bin, nor belongs to an entry that is."""
        if not self.lists_leave_the_bin_out:
            return self.items
        in_the_bin = {item["key"] for item in self.items if item["data"].get("deleted")}
        return [
            item
            for item in self.items
            if item["key"] not in in_the_bin and item["data"].get("parentItem") not in in_the_bin
        ]


def _mentions(item: dict, words: str) -> bool:
    """A rough version of Zotero's search in every field: the words occur somewhere."""
    return words.lower() in json.dumps(item["data"], ensure_ascii=False).lower()


def _meets_the_tag_search(item: dict, wanted: str) -> bool:
    """Zotero's way of searching by tag, as its published source has it.

    A minus sign in front means "does not carry this tag"; a backslash before
    the minus sign means the tag really begins with one. `||` between tags
    means "any of these". Capital letters count.
    """
    negated = wanted.startswith("-")
    if negated:
        wanted = wanted[1:]
    if wanted.startswith("\\-"):
        wanted = wanted[1:]
    any_of = {tag.strip() for tag in wanted.split("||")}
    carried = {tag["tag"] for tag in item["data"].get("tags", [])}
    return not (carried & any_of) if negated else bool(carried & any_of)
