"""Smoke tests for the six sandboxed file primitives (ticket 08).

Seam: the Primitives class — the exact tool surface every Operation's
inner loop sees, on any Wiki Store (ADR 0011).
"""

import re

import pytest

from wikiagent.primitives import Primitives, SandboxError
from wikiagent.store import LocalStore, make_store


@pytest.fixture
def prims(tmp_path):
    wiki = tmp_path / "wiki"
    sources = tmp_path / "sources"
    wiki.mkdir()
    sources.mkdir()
    (wiki / "index.md").write_text("# Concepts\n", encoding="utf-8")
    (wiki / "tables").mkdir()
    (wiki / "tables" / "orders.md").write_text(
        "---\ntype: Table\n---\nSee [customers](/tables/customers.md).\n",
        encoding="utf-8",
    )
    (sources / "notes.txt").write_text("raw source material", encoding="utf-8")
    return Primitives(LocalStore(wiki), sources)


def test_read_file_from_wiki(prims):
    assert prims.read_file("wiki/index.md") == "# Concepts\n"


def test_read_file_from_sources(prims):
    assert prims.read_file("sources/notes.txt") == "raw source material"


def test_write_file_inside_wiki(prims):
    prims.write_file("wiki/tables/customers.md", "---\ntype: Table\n---\nhi\n")
    assert prims.read_file("wiki/tables/customers.md").endswith("hi\n")


def test_write_file_cleans_stray_frontmatter_whitespace(prims):
    # a model occasionally emits a tab/leading space in the YAML block, which
    # breaks parsing intermittently — write_file must normalize it away
    prims.write_file("wiki/tables/customers.md", "---\n\ttype: Table\n  title: X\n---\nhi\n")
    assert prims.read_file("wiki/tables/customers.md") == \
        "---\ntype: Table\ntitle: X\n---\nhi\n"


def test_write_file_index_first_write_is_free(prims):
    prims.write_file("wiki/index.md", "# Concepts\n\n* [Orders](/tables/orders.md)\n")
    assert "orders.md" in prims.read_file("wiki/index.md")


def test_write_file_index_rejects_dropped_entry(prims):
    prims.write_file("wiki/index.md", "# Concepts\n\n* [Orders](/tables/orders.md)\n")
    with pytest.raises(SandboxError):
        # an ingest that overwrites the catalog with only its own new entry —
        # the reported bug: each ingest deleting everything ingested before it
        prims.write_file("wiki/index.md", "# Concepts\n\n* [Invoices](/tables/invoices.md)\n")


def test_write_file_index_allows_dropping_a_dangling_entry(prims):
    """ADR 0021: a catalog entry for a page that exists nowhere is exactly what
    404s, and before this the guard made it permanent — the model could not
    remove it and `ensure_index_entries` only appends. Removing it is a repair.
    The clobbering write above still fails, because that one drops a live page."""
    prims.write_file("wiki/index.md",
                     "* [Orders](/tables/orders.md)\n* [Ghost](/tables/ghost.md)\n")
    prims.write_file("wiki/index.md", "* [Orders](/tables/orders.md)\n")
    assert "ghost.md" not in prims.read_file("wiki/index.md")


def test_write_file_index_allows_growth_and_rewording(prims):
    prims.write_file("wiki/index.md", "# Concepts\n\n* [Orders](/tables/orders.md)\n")
    prims.write_file(
        "wiki/index.md",
        "# Concepts\n\n## Tables\n* [Orders table](/tables/orders.md)\n"
        "* [Invoices](/tables/invoices.md)\n",
    )
    content = prims.read_file("wiki/index.md")
    assert "orders.md" in content and "invoices.md" in content


def test_write_file_into_sources_cannot_touch_the_raw_source(prims, tmp_path):
    # `sources/` is both a read-only tool root and an OKF subdirectory kind, and
    # the model means the latter. The write lands in the wiki (ADR 0024); the raw
    # source tree stays untouched, which is the sandbox guarantee that matters.
    prims.write_file("sources/notes.txt", "overwrite attempt")
    assert (tmp_path / "sources" / "notes.txt").read_text() == "raw source material"
    assert (tmp_path / "wiki" / "sources" / "notes.txt").read_text() == "overwrite attempt"


def test_evidence_tree_is_read_only_and_says_so_usefully(tmp_path):
    """The third tree is read-only in the primitive layer, not by convention
    (ADR 0018, upheld by ADR 0026) — and a write aimed at it is redirected into
    the wiki, so the evidence on disk is untouched either way (ADR 0024)."""
    wiki, sources, evidence = (tmp_path / n for n in ("wiki", "sources", "evidence"))
    for d in (wiki, sources, evidence):
        d.mkdir()
    (evidence / "leave-policy.md").write_text("25 days\n", encoding="utf-8")
    prims = Primitives(LocalStore(wiki), sources, evidence)

    assert prims.read_file("evidence/leave-policy.md") == "25 days\n"
    prims.write_file("evidence/leave-policy.md", "20 days")
    assert (evidence / "leave-policy.md").read_text() == "25 days\n"
    assert (wiki / "evidence" / "leave-policy.md").read_text() == "20 days"

    # Unconfigured, the error names the setting to fix rather than the failure.
    bare = Primitives(LocalStore(wiki), sources)
    with pytest.raises(SandboxError, match="EVIDENCE_DIR"):
        bare.read_file("evidence/leave-policy.md")


def test_write_file_assumes_wiki_when_the_root_is_missing(prims, tmp_path):
    # The phantom-page bug: the prompt teaches "services/x.md", write_file wanted
    # "wiki/services/x.md", every call errored and the model narrated success.
    assert prims.write_file("services/payments.md", "---\ntype: Concept\n---\nhi\n") \
        == "wrote wiki/services/payments.md"
    assert (tmp_path / "wiki" / "services" / "payments.md").exists()
    # reserved-name and read-only guards still apply to the assumed path
    with pytest.raises(SandboxError):
        prims.write_file("log.md", "anything")
    with pytest.raises(SandboxError):
        prims.write_file("AGENTS.md", "sneaky rewrite")


def test_write_file_normalizes_tool_path_cross_links(prims, tmp_path):
    # The model mixes the two path forms and writes in-page links as
    # `/wiki/services/x.md`. Every consumer compares hrefs to store.walk()
    # ("services/x.md"), so the page's links go dead and the catalog duplicates.
    prims.write_file("wiki/index.md",
                     "* [Payments](/wiki/services/payments.md) - p\n"
                     "* [Invoicing](wiki/services/invoicing.md) - i\n"
                     "* [Wikipedia](https://en.wikipedia.org/wiki/Invoice) - ext\n")
    written = (tmp_path / "wiki" / "index.md").read_text()
    assert "/wiki/services" not in written
    assert "(services/payments.md)" in written  # LocalStore stores page-relative
    assert "(services/invoicing.md)" in written
    assert "https://en.wikipedia.org/wiki/Invoice" in written  # external untouched


def test_write_file_agents_md_rejected(prims):
    # the wiki-conventions doc is human-owned; the agent must never rewrite it
    with pytest.raises(SandboxError):
        prims.write_file("wiki/AGENTS.md", "sneaky rewrite")


def test_path_traversal_rejected(prims):
    for bad in ("wiki/../escape.md", "sources/../../etc/passwd", "/etc/passwd", "C:/x.md"):
        with pytest.raises(SandboxError):
            prims.read_file(bad)
    with pytest.raises(SandboxError):
        prims.write_file("wiki/../outside.md", "x")
    # the assumed-wiki/ redirect must not become an escape hatch
    with pytest.raises(SandboxError):
        prims.write_file("../outside.md", "x")


def test_unknown_root_rejected(prims):
    with pytest.raises(SandboxError):
        prims.read_file("elsewhere/file.md")


def test_list_dir(prims):
    top = prims.list_dir("wiki")
    assert "index.md" in top and "tables/" in top
    assert prims.list_dir("wiki/tables") == ["orders.md"]
    assert prims.list_dir("sources") == ["notes.txt"]


def test_grep_wiki(prims):
    hits = prims.grep(r"customers\.md")
    assert len(hits) == 1
    assert hits[0].startswith("wiki/tables/orders.md:")


def test_grep_sources(prims):
    hits = prims.grep("raw source", root="sources")
    assert hits == ["sources/notes.txt:1:raw source material"]


def test_grep_no_match(prims):
    assert prims.grep("zzz-not-there") == []


def test_write_file_log_md_rejected(prims):
    # log.md is append-only — the LLM must go through append_log, never write_file
    with pytest.raises(SandboxError):
        prims.write_file("wiki/log.md", "anything")


def test_append_log_creates_file_with_bracketed_timestamp(prims):
    prims.append_log("Creation: first.")
    content = prims.read_file("wiki/log.md")
    assert re.fullmatch(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] - Creation: first\.\n",
                        content)


def test_append_log_appends_new_line_at_the_bottom(prims):
    prims.append_log("Creation: first.")
    prims.append_log("Update: second.")
    lines = [ln for ln in prims.read_file("wiki/log.md").splitlines() if ln.strip()]
    assert len(lines) == 2
    assert lines[0].endswith("Creation: first.")
    assert lines[1].endswith("Update: second.")


def test_append_log_reports_what_write_file_actually_wrote(prims):
    """ticket 14: the log entry carries a mechanical `wrote: ...` line sourced
    from the write accumulator, never from the model's own claim."""
    prims.write_file("wiki/tables/customers.md", "---\ntype: Table\n---\nhi\n")
    prims.append_log("Creation: added a customers table.")
    log = prims.read_file("wiki/log.md")
    assert "Creation: added a customers table." in log
    assert "wrote: tables/customers.md" in log


def test_append_log_omits_wrote_line_when_nothing_was_written(prims):
    prims.append_log("Update: reviewed the page, no changes needed.")
    assert "wrote:" not in prims.read_file("wiki/log.md")


def test_append_log_consumes_the_write_accumulator(prims):
    """A second append_log call must not re-report the first call's write."""
    prims.write_file("wiki/tables/customers.md", "---\ntype: Table\n---\nhi\n")
    prims.append_log("Creation: first.")
    prims.append_log("Update: second, nothing new written.")
    lines = [ln for ln in prims.read_file("wiki/log.md").splitlines() if ln.strip()]
    assert sum("wrote:" in ln for ln in lines) == 1


def test_reset_writes_clears_the_accumulator(prims):
    prims.write_file("wiki/tables/customers.md", "---\ntype: Table\n---\nhi\n")
    prims.reset_writes()
    prims.append_log("Update: unrelated.")
    assert "wrote:" not in prims.read_file("wiki/log.md")


def test_append_log_entries_are_blank_line_separated(prims):
    # a single '\n' is a CommonMark soft break (renders as one line on xWiki) —
    # entries must be separated by a blank line so each renders on its own line
    prims.append_log("Creation: first.")
    prims.append_log("Update: second.")
    assert "\n\n" in prims.read_file("wiki/log.md")


def test_make_store_selects_local(tmp_path):
    store = make_store("local", wiki_dir=tmp_path)
    assert isinstance(store, LocalStore)


def test_make_store_unknown_backend(tmp_path):
    with pytest.raises(ValueError):
        make_store("gopher", wiki_dir=tmp_path)
