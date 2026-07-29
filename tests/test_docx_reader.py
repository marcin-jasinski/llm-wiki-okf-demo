"""The .docx read path (ticket 05).

Seam: `docx_to_markdown` alone, plus the two places Primitives routes a
read-only local file through it (read_file and grep). The fixture is a
generated .docx rather than a checked-in binary — a Word file in git is a
blob nobody can review in a diff.
"""

import docx
import pytest

from wikiagent.docx_reader import docx_to_markdown
from wikiagent.primitives import Primitives
from wikiagent.store import LocalStore


@pytest.fixture
def sample_docx(tmp_path):
    """A miniature 2019-style design doc: headings, bold, bullets, a table."""
    d = docx.Document()
    d.add_heading("Payments Integration Design", level=1)
    d.add_heading("Invoice creation", level=2)
    p = d.add_paragraph("Payments calls ")
    p.add_run("POST /api/v1/invoices").bold = True
    p.add_run(" synchronously on capture.")
    d.add_paragraph("Retried three times.", style="List Bullet")
    table = d.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Endpoint"
    table.rows[0].cells[1].text = "Method"
    table.rows[1].cells[0].text = "/api/v1/invoices"
    table.rows[1].cells[1].text = "POST"
    d.add_paragraph("Author: J. Kowalski")
    path = tmp_path / "design.docx"
    d.save(path)
    return path


def test_headings_become_markdown_headings(sample_docx):
    md = docx_to_markdown(sample_docx)
    assert "# Payments Integration Design" in md
    assert "## Invoice creation" in md


def test_bold_runs_survive(sample_docx):
    # bold is how a Word design doc emphasises the endpoint that later drifts
    assert "**POST /api/v1/invoices**" in docx_to_markdown(sample_docx)


def test_bold_run_keeps_surrounding_spaces(sample_docx):
    md = docx_to_markdown(sample_docx)
    assert "Payments calls **POST /api/v1/invoices** synchronously on capture." in md


def test_list_items_become_bullets(sample_docx):
    assert "- Retried three times." in docx_to_markdown(sample_docx)


def test_table_becomes_a_markdown_table(sample_docx):
    md = docx_to_markdown(sample_docx)
    assert "| Endpoint | Method |" in md
    assert "| --- | --- |" in md
    assert "| /api/v1/invoices | POST |" in md


def test_document_order_is_preserved(sample_docx):
    # python-docx exposes paragraphs and tables as separate collections; reading
    # them in collection order would float the endpoint table away from the
    # heading it belongs under and out of the prose that qualifies it
    md = docx_to_markdown(sample_docx)
    assert md.index("## Invoice creation") < md.index("| Endpoint | Method |")
    assert md.index("| Endpoint | Method |") < md.index("Author: J. Kowalski")


def test_pipe_in_cell_is_escaped(tmp_path):
    d = docx.Document()
    t = d.add_table(rows=1, cols=1)
    t.rows[0].cells[0].text = "GET | POST"
    path = tmp_path / "pipes.docx"
    d.save(path)
    assert "| GET \\| POST |" in docx_to_markdown(path)


@pytest.fixture
def prims(tmp_path, sample_docx):
    wiki = tmp_path / "wiki"
    sources = tmp_path / "sources"
    wiki.mkdir()
    sources.mkdir()
    sample_docx.rename(sources / "design.docx")
    (sources / "notes.txt").write_text("plain text still works", encoding="utf-8")
    return Primitives(LocalStore(wiki), sources)


def test_read_file_converts_docx(prims):
    # the LLM asks for a source file and gets text — it never learns the format
    assert "# Payments Integration Design" in prims.read_file("sources/design.docx")


def test_read_file_leaves_text_sources_alone(prims):
    assert prims.read_file("sources/notes.txt") == "plain text still works"


def test_grep_searches_inside_docx(prims):
    # .docx is a zip: without conversion grep hits a UnicodeDecodeError and
    # silently skips the file, giving a partial view the model believes is whole
    hits = prims.grep("api/v1/invoices", root="sources")
    assert any(h.startswith("sources/design.docx:") for h in hits)
