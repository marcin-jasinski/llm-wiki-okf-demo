"""Convert a .docx source to markdown text (ADR 0020).

The seam is deliberately narrow: one function, path in / markdown out, called
from the read-only local read path in `primitives`. The LLM asks for a source
file and gets text — it never learns the format, so no prompt, Operation or
tool spec mentions Word.

What survives, and why: headings (they carry the document's structure),
lists, bold runs, and tables. An architecture doc's endpoint table flattened
into prose soup would destroy the very claims a Verify run has to check, so
tables are converted cell-for-cell in document order. Everything else Word
records — fonts, colours, comments, revision marks, images — is dropped.
"""

from itertools import groupby
from pathlib import Path

import docx
from docx.opc.exceptions import PackageNotFoundError
from docx.table import Table
from docx.text.paragraph import Paragraph

# What a whole-tree scan should skip rather than die on: a binary that isn't
# text, or a .docx that isn't a readable zip (the watcher polls every 3s, so a
# file still being copied in gets seen half-written).
UNREADABLE = (UnicodeDecodeError, PackageNotFoundError)


def _text(paragraph: Paragraph) -> str:
    """Paragraph text with bold runs wrapped in `**`.

    Word splits a sentence into runs at every formatting change, so adjacent
    runs are grouped before wrapping — otherwise a two-run bold phrase comes
    out as `**POST **/api/v1/invoices**`. Whitespace at the edge of a bold run
    stays outside the markers, or the emphasis would swallow the word spacing.
    """
    parts = []
    for bold, runs in groupby(paragraph.runs, key=lambda r: bool(r.bold)):
        chunk = "".join(r.text for r in runs)
        core = chunk.strip()
        if bold and core:
            lead = chunk[: len(chunk) - len(chunk.lstrip())]
            trail = chunk[len(chunk.rstrip()) :]
            chunk = f"{lead}**{core}**{trail}"
        parts.append(chunk)
    return "".join(parts).strip()


def _paragraph(paragraph: Paragraph) -> str:
    text = _text(paragraph)
    if not text:
        return ""
    style = ((paragraph.style.name if paragraph.style else None) or "").lower()
    if style.startswith("heading"):
        level = style.removeprefix("heading").strip()
        return f"{'#' * (int(level) if level.isdigit() else 1)} {text}"
    if style == "title":
        return f"# {text}"
    if "list number" in style:
        return f"1. {text}"
    if "list" in style:  # List Bullet, List Paragraph — Word's usual bullet styles
        return f"- {text}"
    return text


def _cell(cell) -> str:
    """One cell, flattened to a single line — a markdown table row has nowhere
    to put a line break, and `|` inside a cell would end it early."""
    text = " ".join(_text(p) for p in cell.paragraphs).strip()
    return text.replace("|", "\\|") or " "


def _table(table: Table) -> str:
    rows = [[_cell(c) for c in row.cells] for row in table.rows]
    if not rows:
        return ""
    header, *body = rows
    # ponytail: first row is the header, always. Word marks header rows in
    # tblPr, but 2019-era docs rarely set it and a wrong guess is worse than a
    # consistent one; read tblPr if a real corpus ever needs headerless tables.
    lines = ["| " + " | ".join(header) + " |",
             "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def docx_to_markdown(path: Path | str) -> str:
    """Read a .docx file as markdown.

    Walks the body element rather than `document.paragraphs` + `document.tables`:
    those are two separate collections, so reading them in turn would lift every
    table out of the prose that qualifies it.
    """
    document = docx.Document(str(path))
    blocks = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            block = _paragraph(Paragraph(child, document))  # type: ignore[arg-type]
        elif child.tag.endswith("}tbl"):
            block = _table(Table(child, document))  # type: ignore[arg-type]
        else:
            continue  # sectPr and friends: layout, not content
        if block:
            blocks.append(block)
    return "\n\n".join(blocks) + "\n"
