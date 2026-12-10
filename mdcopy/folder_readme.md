# Markdown copies of a Zotero library

This file tells an AI agent, or a person, how to find, read and cite what is in this folder. It is written by Markdown Copy for Zotero (`mdcopy`) and put back as it was each time the tool converts or refreshes, so notes added to it by hand are lost.

## What this folder is

- Each `.md` file is a copy of one PDF or EPUB attachment in a Zotero library, converted to Markdown. One attachment gives one file.
- The copies are **converted, not clean**. A PDF copy was made by an OCR engine, a program that reads the text off the pages. An EPUB copy was made from the EPUB's own text, with no OCR, so its words are the e-book's; its layout and headings are the tool's reading of the e-book's markup. "What not to trust", below, says what that means for quoting.
- A file's name is `Author - Year - Title [KEY].md`. `KEY` is Zotero's key for the attachment. The name is given when the copy is first made and never changes afterwards, even if the title or author is corrected in Zotero. The metadata header inside the file is what follows Zotero.
- `_index.jsonl` lists every copy. `_README.md` is this file. Neither is a copy. Nor is any other file whose name does not end with a key in brackets: the folder may hold notes of the user's own, which the tool leaves alone.
- A copy is written whole or not at all, so a `.md` file that is here is complete. `_unfinished.tmp`, if it is here, is what the tool was writing when it was stopped; it is not a copy.
- If pictures were kept for a copy, they are in a subfolder named as the copy is, without `.md`: the pictures of `Author - Year - Title [KEY].md` are in `Author - Year - Title [KEY]`. When the copy is made again, the pictures it no longer has are removed, and the subfolder goes if nothing is left in it. A file you put in the subfolder yourself is left alone: the tool removes only files with the names it gives pictures, `page-12-picture-1.jpeg` in a PDF copy and `picture-1.png` in an EPUB copy.
- The folder shows Zotero as it stood when the tool last read it: a copy's metadata header is brought up to date only when the user runs `mdcopy refresh`. The tool never writes to Zotero.

## Finding

- Search `_index.jsonl`. It is plain text with one line for each copy. Each line is a JSON object: `file` is the copy's file name, and the other fields are those of the copy's metadata header.
- The fields to search are `authors`, `year`, `title`, `publication`, `citation_key`, `doi`, `isbn`, `zotero_tags`, `collections` and `abstract`. A plain text search for a family name, a word of a title, a citation key, a tag or a collection finds the line; then open the file named in `file`.
- `authors` are written family name first, as in `"Marlowe, Ada"`. A translator or an editor is not listed when the work has an author.
- `collections` are written with the collections they sit in, as in `"Coast / Signals"`.
- A field Zotero has nothing for is `null`, or an empty list.
- The file names carry author, year and title, so listing the folder is informative too. Two authors are both named; with more than two, the first is followed by "et al.".
- The index names only files that were in the folder when the tool last converted or refreshed.

## Reading

Every file is plain UTF-8 text. A copy has two parts: a metadata header at the top, and below it the body, the text of the work with page markers.

### The metadata header

- The header is the lines between the two lines of `---` at the top, in YAML. The tool writes one field to a line; a program such as Obsidian may lay the same fields out over more lines. Read it first, to confirm that you have the right work, and read its `warnings` before you quote.
- The first fields, from `title` to `abstract`, describe the work as Zotero has it.
- The next say how the copy was made: `source_file`, `source_format`, `converter_tool`, `converter_engine`, then the settings in force when it was made (`reading_mode`, `forced OCR on` or `balanced mode`; `mathematics_reading`, `on` or `off`; `keep_pictures`, `all` or `off`; `page_batch_size`, how many pages the engine read at a time; `low_video_memory`, `on` or `off`; `margin_sides`, `margin_top` and `margin_bottom`, the margins at the left and right, the top and the bottom, in percent of the page), `converted_on`, `page_count`, `pages_read_from_image` and `pages_read_from_pdf_text` (how many pages the engine read from their picture, and how many from the PDF's own text), then `printed_pages_read`, `printed_pages_inferred` and `printed_pages_none` (how many pages have a printed number that was read, one that was inferred, or none), `flags` and `warnings`.
- `forced OCR on` means every page was read from its image. In `balanced mode`: The engine decides page by page. Where it judges the PDF's own text usable, the words come from that text; every other page is read from the image. The two counts say how many pages went each way.
- A block of text that lay wholly inside a margin of a PDF page was left out of the body: a stamp printed down the side of every page, for instance. A margin of `0` left nothing out at that edge. Running headers and footers are left out whatever the margins are: the engine knows them by its own labels, and the margins are for text those did not catch.
- A copy of an EPUB was made by the tool itself, with no engine: its `converter_engine` is `null`, and so are the settings that are the engine's (all but `keep_pictures`), `page_count`, the two counts of pages read each way and `printed_pages_none`; its `printed_pages_read` is the number of printed markers.
- The last three fields are the copy's own record: `zotero_version`, `source_fingerprint` and `body_fingerprint`. A fingerprint is a short code worked out from the contents of the source file, or of the body, which changes when they change; by the two of them the tool notices a change to a copy it has no note of. `zotero_version` is for information only: it is the version number Zotero gave the item on the computer that last wrote the header, and it means nothing on another computer. The body is yours to correct: once the body no longer matches `body_fingerprint`, the tool treats the copy as hand-edited and does not write over it unasked. Leave the three fields as they are.
- The fields the tool writes follow Zotero. To change what a copy says of the work, from `title` to `abstract`, change it in Zotero and run `mdcopy refresh`; a change made to one of those fields in the copy is put back at the next refresh. What the tool recorded about the conversion, from `source_file` on, it cannot put back: leave those fields as they are.
- A field you add to the header yourself is kept. When the tool rewrites a header it writes every field on one line, yours included, after its own; the value stays the same.

### Page markers

- Page markers stand on lines of their own, before the text of their page.
- `{12}` is the physical marker: the page's position in the PDF, counted from 1 as a PDF viewer counts. Every page of a PDF copy has one.
- `<!-- Page: 170 -->` is the printed marker: the page number printed on the page, as it was read from the page. It stands on a line of its own after the physical marker. It may be a roman numeral, as in `<!-- Page: xi -->`.
- `<!-- Page: 171 (inferred) -->` is a printed page number that was not read but worked out from the numbers on the pages before and after.
- A printed marker is written only where the number can be trusted: it must be one of a run of numbers that rise by one from page to page, of which three at least were read. The pages before the first such number and after the last have none, and a short document may have none at all.
- To read a page, search for its marker and read from there to the next marker.

### The body

- Running headers and footers are left out of the body where the engine recognised them.
- Notes stand apart from the running text, after the text of their page or at the end of a chapter. A note opens with its number, as `<sup>1</sup>` or as a plain number at the start of a line. The numbers in the running text that point to notes are not linked to them. Do not quote a note as if it were the argument.
- Where a picture was kept there is an ordinary Markdown picture link to its file in the copy's subfolder, whose text is, for example, "Picture on physical page 12". Where one was left out there is the comment `<!-- Picture on physical page 12: not kept -->`. Either way a figure belongs at that place, and the passage around it is not complete without it.
- A formula set on lines of its own is written as LaTeX.

### Copies of EPUBs

- A copy of an EPUB has no physical markers, because an EPUB has no fixed pages. It has printed markers only if the EPUB itself records the page numbers of the print edition, and they stand where the EPUB says each printed page begins, which may be in the middle of a paragraph: the paragraph is then broken at the marker. A printed marker in an EPUB copy is never inferred. When the EPUB records no page numbers, the copy's `warnings` say so.
- The headings follow the book's own contents list: each entry is a heading at the level its nesting in the list gives it, and a heading the list does not name stands one level below the entry it falls under. A title the e-book marks only by its style, and not as a heading, is a heading only if the contents list names it. Where the EPUB has no contents list that could be used, the headings are at the levels the book itself marks, and the copy's `warnings` say so.
- Block quotations are marked with `>` where the e-book marks them.
- For pictures, the link's text is "Picture" and the comment is `<!-- Picture: not kept -->`, since there is no physical page to name.

## Citing

- Cite a passage by its printed page: the nearest printed marker above it. If that marker says `(inferred)`, say that the page number was inferred.
- A page with no printed marker has no page number the tool could trust; it was left out on purpose, because a wrong number is worse than a missing one. Do not make one up. Point to the place by its physical marker instead, as "physical page 12 of the PDF".
- For a copy of an EPUB with no printed markers, cite by chapter and section.
- `citation_key` is the key the user's writing tools know the work by.
- `zotero_link` opens the item in Zotero on the user's computer (for a `parentless` copy, the attachment). Give it to the user as the way back to the source.
- Quote exactly what the copy says. If a word looks wrong, quote it as it stands and say that it may be a misreading.

## What not to trust

The copies are converted, not clean. The text of a PDF copy is what the OCR engine, Marker with its Surya models, made of each page, and nobody has proofread it. Its mistakes are the engine's: the tool leaves them as they are and does not correct them. Quote what is there, and flag a word that looks wrong. The engine errs most in scans, least in clean print; an EPUB copy's words are the e-book's own.

What the engine gets wrong:

- **Characters.** Letters, accents, Greek and symbols are sometimes misread, and so is punctuation: a comma read as a full stop makes a sentence seem to end where it does not. Quote a doubtful word as it stands, and do not rest a reading on where a sentence ends.
- **Missing text.** A few words of a line may be missing. A line the engine took for a running header, such as a chapter label, may be missing from the body. Do not read meaning into a gap.
- **A second set of page numbers.** Page numbers printed in the margin beside the text, such as the original edition's in a translation, are mostly missing from a copy. Cite them from the PDF.
- **Text that is not the author's.** A previous owner's handwriting may appear as text, and a running header may appear as a heading. Treat odd fragments with suspicion.
- **Structure.** Heading levels in PDF copies are not reliable: use headings as landmarks, not as an outline. Block quotations are not marked in PDF copies, so a passage may be the author quoting someone else. In scans, italics are often not marked, so a word without them may still be a title or an emphasis. An index or contents page may come out as a table whose rows pair unrelated entries: do not read a row as one statement. In a contents page written as a table, words and page numbers may be misread: find a chapter by its heading in the text, and cite by the page markers.
- **Pictures and formulas.** Words inside a picture, its labels and captions set in the image, are not read. Display formulas are LaTeX. Formulas and symbol notation inside a line may be garbled unless the copy was made with mathematics reading on, which its header records in `mathematics_reading`.

What the tool's own marks rest on:

- **A large block taken for a running header** is kept in the body, and named in the copy's `warnings`. A short line taken for one may be missing, as said above.
- **Text in the margins.** A block of text lying wholly inside a margin of its page was left out of the body, and the copy's `warnings` say how many words were left out, and on which pages. It is nearly always a stamp or a mark that is not the author's; a side note that narrow, that close to the edge, would have gone with it. Where a warning names a page and something seems to be missing there, say so and point to the page.
- **A printed marker** rests on the numbers rising with the pages, not on anyone having checked them. Where the page numbers themselves were not read, numbers of another kind that rise the same way on three pages or more could be marked in their place: plates, poems or exercises numbered one after another, or the days of a diary with a day to a page.
- **A warning of runaway repetition** names a page where a phrase came ten times or more in a row. The repeated phrase is almost always invented by the engine; once in a while a page really repeats something, such as a link's address or a reproduced artwork. The phrase is kept once, and the comment `<!-- Runaway repetition cut: 60 more times -->` stands where the rest was cut: it gives the count, so what stood there can be worked out. A repetition inside a formula is not cut, since real mathematics can repeat an entry many times; its warning says so. Short stray lines beside it are not caught and stay, and other text on that page may be invented too.

## Flags

The `flags` field of a copy's header, and of its line in the index, is brought up to date by `mdcopy refresh`, so it says how the copy stood when `mdcopy refresh` was last run, or when the copy was made if that was later. It may hold:

- `stale`: the file in Zotero has changed since the copy was made, so the copy may not match what is now in Zotero.
- `orphaned`: the item or the attachment is no longer in Zotero. The copy was kept.
- `hand-edited`: the body has been changed since the tool wrote it. The tool does not write over such a copy unless it is told to.
- `parentless`: the attachment has no parent item in Zotero, so the header has little to say about the work: the attachment's own title, tags and collections, and no author, year or citation key. Its `zotero_link` opens the attachment itself.
- `file missing`: Zotero knows the attachment, but its file was not where Zotero said.

When you rely on a copy that is stale or orphaned, tell the user.

## Credit and licence

- The PDF copies are made with [Marker](https://github.com/datalab-to/marker) and its text-recognition models, [Surya](https://github.com/datalab-to/surya), both by Datalab. Each copy's `converter_engine` field names the engine and the version that made it.
- The Surya model files carry their own licence, the AI Pubs Open RAIL-M License (Modified): <https://github.com/datalab-to/surya/blob/v0.17.1/MODEL_LICENSE>
- That licence places conditions on converted text as well as on the models: credit to the licensor with a link to the model and a copy of the licence (clause 7), and a share-alike condition (clause 8). Read both clauses before passing these copies on to anyone else.
- Markdown Copy for Zotero itself is free software under the GNU General Public License, version 3.
