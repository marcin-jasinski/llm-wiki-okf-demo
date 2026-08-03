"""scripts/setup_legacy_demo.py (ticket 09): the pure logic behind the
one-command pre-demo setup, exercised without touching the real demo/
directories, a live xWiki, or a real LLM. main() itself (reset_sources.main(),
reset_xwiki.main(), a real wikiagent.config.build()) is deliberately NOT
tested here — it always targets the real demo/sources + demo/wiki and a
possibly-live xWiki space, which a unit test must never touch.
"""

from types import SimpleNamespace

from scripts.setup_legacy_demo import _baseline_docs, _ingest_baseline, _verify_baseline
from wikiagent import okf
from wikiagent.primitives import Primitives
from wikiagent.store import LocalStore


def test_baseline_docs_is_the_five_tracked_docx():
    docs = _baseline_docs()
    assert len(docs) == 5
    assert all(name.endswith(".docx") for name in docs)
    assert "payments-invoicing-integration-design.docx" in docs
    assert "payments-oncall-runbook.docx" in docs


class _FakeOps:
    def __init__(self, reports=None, records=None):
        self.reports = reports or {}
        self.records = records or {}
        self.ingested = []
        self.verified = []

    def ingest(self, source):
        self.ingested.append(source)
        return self.reports.get(source, "Ingested.")

    def verify(self, page):
        self.verified.append(page)
        return self.records.get(page, {"page": page, "commit": "abc", "findings": []})


def test_ingest_baseline_copies_every_doc_and_ingests_it(tmp_path, capsys):
    sources = tmp_path / "sources"
    sources.mkdir()
    ops = _FakeOps()
    _ingest_baseline(ops, sources)
    docs = _baseline_docs()
    assert sorted(p.name for p in sources.iterdir()) == docs
    assert ops.ingested == [f"sources/{name}" for name in docs]
    out = capsys.readouterr().out
    for name in docs:
        assert name in out


def test_verify_baseline_applies_findings_and_refreshes_the_badge(tmp_path, capsys):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    prims = Primitives(LocalStore(wiki), tmp_path / "sources")
    prims.write_file("wiki/services/payments.md",
                     "---\ntype: Concept\ntitle: Payments\n---\n\n# Invoice creation\n\nx\n")
    prims.write_file("wiki/index.md",
                     "* [Payments](/services/payments.md) - x\n")
    findings = [{"claim": "x", "outcome": "confirmed", "found_at": "evidence/x.java:1",
                "reachable_from": "evidence/y.java:2"}]
    ops = _FakeOps(records={
        "services/payments.md": {"page": "services/payments.md", "commit": "abc",
                                 "findings": findings},
    })
    _verify_baseline(ops, prims)
    assert ops.verified == ["services/payments.md"]
    page = prims.store.read("services/payments.md")
    fm, _ = okf.parse_frontmatter(page)
    assert fm["status"] == "active"
    index = prims.store.read("index.md")
    assert "\U0001F7E2 [Payments](/services/payments.md)" in index
    assert "[verify]" in capsys.readouterr().out


def test_verify_baseline_skips_a_failed_record_without_writing(tmp_path):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    prims = Primitives(LocalStore(wiki), tmp_path / "sources")
    original = "---\ntype: Concept\ntitle: Payments\n---\n\nx\n"
    prims.write_file("wiki/services/payments.md", original)
    ops = _FakeOps(records={
        "services/payments.md": {"page": "services/payments.md", "commit": "abc",
                                 "error": "no JSON", "findings": []},
    })
    _verify_baseline(ops, prims)
    assert prims.store.read("services/payments.md") == original
