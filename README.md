# Markdown Copy for Zotero

Markdown Copy for Zotero (`mdcopy`) is one way to let any AI agent read your Zotero library. It converts each PDF and EPUB to a Markdown file, once, on your own computer, and keeps the files in one flat folder. What you do with the folder is your call: point an agent at it, feed it to a RAG pipeline, or build an LLM wiki on it.

For each one the tool:

- writes one file, `Author - Year - Title [KEY].md`, whose name never changes afterwards;
- reads a PDF with a local OCR engine, from the page images by default, so a scan's old text layer is not used, and converts an EPUB from its own markup, without OCR;
- puts a YAML header on top: Zotero's metadata (title, authors, year, citation key, DOI, tags, collections, abstract, a `zotero://` link back) and a record of the conversion (engine and version, settings, date, warnings);
- marks every PDF page with its position in the file, `{12}`, and with the page number printed on it, `<!-- Page: 170 -->`, where that number can be trusted, so a passage can be cited by page (an EPUB has no fixed pages, so its copy carries printed page numbers only where the e-book records them);
- tidies the engine's text in a few fixed ways: it removes lines of stray `#` signs and the dot leaders of a contents page, writes note numbers as `<sup>1</sup>`, and cuts the repeats of a phrase the engine wrote ten times or more in a row, naming it in the header's `warnings`;
- leaves out text printed in the side margins of a PDF page, such as a publisher's download stamp;
- leaves a one-line placeholder where a picture was, or keeps the pictures in a subfolder and links them;
- lists the copy in `_index.jsonl`, one JSON object to a line, with the same metadata.

The folder also holds `_README.md`, which tells an agent how to search the index, read a copy, cite by page, and what not to trust.

**Version one installs and is tested on Windows only.**

## A copy

Made up and shortened:

```markdown
---
title: "The Tidewater Almanac"
authors: ["Marlowe, Ada"]
year: 1987
citation_key: "marlowe1987"
zotero_link: "zotero://select/library/items/..."
collections: ["Coast / Signals"]
# ... more fields: tags, abstract, how and when the copy was made, warnings
---

{12}

<!-- Page: 170 -->

The text of the page, as Markdown.
```

## The engine

PDFs are read by [Marker](https://github.com/datalab-to/marker) 1.10.2 with [Surya](https://github.com/datalab-to/surya) 0.17.1 models, both pinned. These are not the newest releases, on purpose. In my tests on a small set of scholarly PDFs, Marker 2 replaced some technical terms with commoner words and silently corrected misprints, while the older engine kept the words as printed. Quoting and citing need the words as printed.

Support for other engines is planned, MinerU first.

## Using the folder

The folder is the whole interface. The tool builds no search index and runs no server.

- **Agent with file access:** point it at the folder and have it read `_README.md` first.
- **RAG, a wiki, anything else:** the copies are UTF-8 Markdown with YAML front matter, and `_index.jsonl` carries the same metadata. Keep the page markers when you chunk, and a passage can be traced back to its page.
- **Obsidian:** the folder works as a vault, or inside one.

## Compared with a Zotero MCP server

An MCP server works at inference time: the model calls the server's tools (search, metadata, full text, annotations) during the conversation. Markdown Copy works ahead of time, as a batch conversion, and the model then uses its ordinary file tools on the result.

**Token efficiency**

- **No tool definitions in context.** An MCP server's tool definitions are loaded into the model's context unless the client defers them, and a full-featured Zotero server exposes dozens of tools. A folder adds none.
- **The agent reads only what it needs.** It can grep `_index.jsonl` to find a work, grep the copy to find a passage, and read just the lines between two page markers.
- **Text, not page images.** Where a PDF's text layer is missing or garbled, a common fallback at read time is the page image, which costs far more tokens than the same page as Markdown. Here the OCR is already done.
- **The reading is a one-time compute cost,** on your own device, not repeated at each query.

**Accuracy**

- **Scans and older PDFs.** The words are read afresh from the page image. A scan's embedded text layer is whatever OCR was run on it years ago, or nothing. For a born-digital PDF the embedded text is already reliable, so there the gain is structure and page numbers, not the words.
- **Structure.** Headings (though not always at the right level), notes kept apart from the running text, running headers and footers left out, and display formulas as LaTeX. Flat text extraction loses most of this.
- **Citable pages.** The printed page number is marked only where it can be trusted, an inferred one is marked as inferred, and the position in the PDF is always there.
- **The same text at every read,** with the engine, settings and warnings on record in the header. A correction you make to a copy by hand stays: the tool does not write over a hand-edited copy unless told to.

**What an MCP server does better**

- Metadata is live, with no snapshot to refresh.
- It can work with annotations, and some servers write notes and tags back to Zotero. This tool only reads.
- There is nothing to convert and no multi-GB install. Some servers have semantic search built in; here retrieval beyond `_index.jsonl` is yours to add.

These points follow from how the two approaches work, and from the servers' own documentation as of December 2026; I have not benchmarked one against the other. The two can be used side by side.

## Limits

The copies are converted, not clean. In PDF copies the engine misreads some characters and punctuation, sometimes drops a few words, may read a previous owner's handwriting as text, and does not reliably mark heading levels, block quotations or italics. It errs most in scans. These mistakes are the engine's, and the tool does not correct them. `_README.md` in the library folder tells an agent what to distrust and how to quote and cite all the same.

## Install

Requirements:

- Windows 10 (version 1803 or later) or Windows 11.
- Zotero (tested with Zotero 10), with its local service on: Settings, Advanced, "Allow other applications on this computer to communicate with Zotero".
- Optional: an NVIDIA graphics card. Without one a page takes about 4 minutes, not 5 to 10 seconds.
- Disk and download: about 2 GB to download with a recent NVIDIA card (2.6 GB with an older one), 0.3 GB without, plus 3.2 GB of model files.

In PowerShell:

```
irm https://raw.githubusercontent.com/Reece-xiii/markdown-copy-for-zotero/main/get-mdcopy.ps1 | iex
```

If the line is refused, or you prefer, download the repository as a ZIP, unpack it, and run `install.bat`.

The installer asks a few questions: whether to use the graphics card, where the library folder goes, whether to add `mdcopy` to your PATH, and whether to fetch the model files. It shows the size of each download before it starts. The tool installs into its own folder; its settings and logs go in `%LOCALAPPDATA%\mdcopy`. It needs no administrator rights and is safe to run again.

Afterwards, in a new terminal, `mdcopy doctor` checks Zotero, the engine, the graphics card and the library folder.

## Commands

| Command | What it does | Zotero open? |
|---|---|---|
| `mdcopy convert <citation-key>` | Converts one item. `--collection NAME`, `--tag TAG` or `--everything` choose more. Lists what it will do, shows the settings for the run and asks before it starts. | Yes |
| `mdcopy refresh` | Brings headers, index and flags up to date with Zotero. Converts nothing. | Yes |
| `mdcopy status` | Shows what is converted, and what failed or was skipped, with reasons. | No |
| `mdcopy settings` | Lists the settings. `mdcopy settings <name>` says what one does; `mdcopy settings <name> <value>` changes it. | No |
| `mdcopy doctor` | Checks that everything a long run needs is in place. | Yes |

- The tool only reads from Zotero, through its local service. It never writes to it.
- It reads your own library. Group libraries are not read.
- Before it converts anything, `convert` shows the settings it will use and asks `Go on?`; the run starts on Enter (with `--everything`, Enter alone means no). This is the moment to check them: each copy is made with the settings of its run, and is not made again when a setting changes. Without a graphics card it then warns how slow the run will be and asks once more. `--yes` goes on without asking, for a run that nobody watches. A run that cannot ask, because it is not in a terminal window or its output is sent to a file, needs `--yes` and stops without it.
- A run can be stopped with Ctrl+C and started again with the same command. Finished copies are left alone, and a long PDF goes on from its last finished batch of pages.
- A copy is made again only when asked (`--redo`, `--redo-stale`), and a file the engine failed on is tried again only with `--retry-failures`. A copy edited by hand is not written over without `--overwrite-hand-edited`.
- `mdcopy convert --help` lists every option.

## Settings

`mdcopy settings` lists all of them. Those that change what a copy says:

| Setting | Values (default first) | Effect |
|---|---|---|
| `reading_mode` | `forced OCR on`, `balanced mode` | `forced OCR on` reads every page from its image. In `balanced mode` the engine decides page by page: where it judges the PDF's own text usable, the words come from that text. Much faster on born-digital PDFs. |
| `mathematics_reading` | `off`, `on` | Turn it on for texts with formulas or symbol notation inside their lines; with it off, such notation may come out garbled. Off keeps Greek words in Greek letters. Formulas on lines of their own are written as LaTeX either way. It acts on pages read from the image: in `balanced mode`, a page taken from the PDF's own text is not affected. |
| `keep_pictures` | `off`, `all` | `all` keeps a file's pictures in a subfolder beside its copy and links them. `off` leaves a one-line note where each was. |
| `margin_sides` | `8`; percent of the page's width, 0 to 25 | Leaves out text printed in the side margins of a PDF page, such as a publisher's stamp down the side: any block of text lying wholly within this percent of the page's width from the left or right edge. The header's `warnings` say how many words this rule left out, and on which pages. `0` turns it off. |
| `margin_top`, `margin_bottom` | `0`; percent of the page's height, 0 to 25 | The same rule at the top and the bottom of the page. Running headers and footers are left out already, whatever these are set to; raise one only for other text at that edge. |

A value with spaces goes in quotation marks: `mdcopy settings reading_mode "balanced mode"`. For one run only: `mdcopy convert ... --mathematics-reading on` or `--keep-pictures all`. Each copy's header records the settings it was made with, and changing a setting does not change copies already made.

## Licence and credit

- **Code:** GNU General Public License, version 3 (GPL-3.0); see [LICENSE](LICENSE). It is GPL-3.0 because Marker 1.10.2 is GPL-3.0-or-later.
- **Engine:** [Marker](https://github.com/datalab-to/marker) and [Surya](https://github.com/datalab-to/surya) are the work of Datalab.
- **Model files:** not part of this tool and not shipped with it. They are downloaded separately, under their own licence, the [AI Pubs Open RAIL-M License (Modified)](https://github.com/datalab-to/surya/blob/v0.17.1/MODEL_LICENSE). Read it before you use the tool.

What that licence means, in short and not as legal advice:

- The model files are free for personal use and for research.
- An organisation with more than 2 million US dollars of gross revenue in the prior year, or more than 2 million US dollars raised in funding, needs a commercial licence from Datalab for any other use. So does one whose product or service competes with Datalab's.
- **It places conditions on the converted text too.** Clause 7 asks for credit to the licensor, a link to the original model and a copy of the licence with anything the models produce. Clause 8, "Share-a-Like", applies the same licence to that output and to anything derived from it. How far clause 8 reaches a copy of your own library made for yourself is not settled by the licence text. Read both clauses before you pass converted copies on. `_README.md` in every library folder carries the credit and points to the licence.
