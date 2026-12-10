"""An agent that has the library folder and nothing else finds a work and opens it."""

import json

from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class AnAgentWithOnlyTheFolder(CommandTest):
    def setUp(self):
        super().setUp()
        for citation_key in (
            made_up.ALMANAC_CITATION_KEY,
            made_up.SALT_CITATION_KEY,
            made_up.LIGHTS_CITATION_KEY,
        ):
            self.mdcopy("convert", citation_key)
        # From here on the test acts as the agent. It may read files in this
        # folder; it may not use Zotero, the tool, or anything the test knows.
        self.folder = self.library_folder

    def search_the_index_for(self, words: str) -> list[dict]:
        """A plain text search: the lines of the index in which the words occur."""
        index = (self.folder / "_index.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in index.split("\n") if words in line]

    def test_it_finds_a_work_by_author_through_the_index_alone_and_opens_the_right_file(self):
        found = self.search_the_index_for("Lindqvist")

        self.assertEqual(len(found), 1)
        # The line names the author in a field of its own, not only in the file name.
        self.assertIn("Lindqvist, Tove", found[0]["authors"])
        text = (self.folder / found[0]["file"]).read_text(encoding="utf-8")
        # The header at the top confirms that it is the right work...
        self.assertIn('\nauthors: ["Okafor, Ines", "Lindqvist, Tove"]\n', text)
        self.assertIn('\ncitation_key: "okaforSignalsTheirKeepers2014"\n', text)
        # ...and the text of the work is below it.
        self.assertIn("Every harbour light on this coast had a keeper", text)

    def test_an_author_with_two_works_gives_two_lines_that_the_titles_tell_apart(self):
        found = self.search_the_index_for("Marlowe")

        self.assertEqual(
            sorted(line["title"] for line in found),
            ["Salt Marsh Ledgers", "The Tidewater Almanac: Notes on a Made-up Coast?"],
        )
        ledgers = next(line for line in found if line["title"] == "Salt Marsh Ledgers")
        text = (self.folder / ledgers["file"]).read_text(encoding="utf-8")
        self.assertIn("The marsh keeps its own accounts.", text)

    def test_the_readme_at_the_top_of_the_folder_tells_it_where_to_search(self):
        readme = (self.folder / "_README.md").read_text(encoding="utf-8")

        self.assertIn("Search `_index.jsonl`", readme)
