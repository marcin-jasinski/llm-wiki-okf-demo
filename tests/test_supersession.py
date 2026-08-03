"""Explicit supersession (ticket 07, ADR 0022): a [SUPERSEDED] heading tag,
flat two-directional frontmatter pointers, and the gated Ingest tool that
queues the edit to an already-published page rather than performing it.
"""

import pytest

from conftest import FakeClient, msg, tool_call
from wikiagent import okf
from wikiagent.agent import Operations, load_prompt
from wikiagent.primitives import Primitives, SandboxError
from wikiagent.router import Router
from wikiagent.store import LocalStore

OLD_PAGE = """\
---
type: Concept
title: Payments to Invoicing
description: How a payment becomes an invoice.
---

# Invoice creation

Payments creates an invoice by calling POST /api/v1/invoices synchronously.

# Capture rules

A capture is refused unless the payment is AUTHORISED.
"""

NEW_PAGE = """\
---
type: Concept
title: Payments to Invoicing (2024 correction)
description: Invoicing moved to Kafka.
---

# Invoice creation

Payments now publishes an InvoiceRequested event to Kafka; a consumer creates the invoice.
"""


# --- the deterministic apply functions -------------------------------------

def test_apply_supersession_marks_the_named_heading():
    out = okf.apply_supersession(OLD_PAGE, "Invoice creation",
                                 new_page="services/payments-2024.md")
    assert "# [SUPERSEDED] Invoice creation" in out
    assert "# Capture rules" in out and "[SUPERSEDED] Capture rules" not in out


def test_apply_supersession_sets_superseded_by_and_preserves_other_keys():
    out = okf.apply_supersession(OLD_PAGE, "Invoice creation",
                                 new_page="services/payments-2024.md")
    fm, _ = okf.parse_frontmatter(out)
    assert fm["superseded_by"] == "services/payments-2024.md"
    assert fm["title"] == "Payments to Invoicing"  # existing keys survive
    assert "status" not in fm  # orthogonal to Verify's status (ADR 0022)


def test_apply_supersession_never_removes_the_superseded_prose():
    out = okf.apply_supersession(OLD_PAGE, "Invoice creation", new_page="x.md")
    assert "Payments creates an invoice by calling POST /api/v1/invoices" in out


def test_apply_supersession_is_idempotent_about_the_tag():
    once = okf.apply_supersession(OLD_PAGE, "Invoice creation", new_page="x.md")
    twice = okf.apply_supersession(once, "Invoice creation", new_page="x.md")
    assert twice.count("[SUPERSEDED] Invoice creation") == 1


def test_apply_supersession_output_is_still_okf_conformant():
    out = okf.apply_supersession(OLD_PAGE, "Invoice creation", new_page="x.md")
    assert okf.check_page(out) == []


def test_mark_supersedes_sets_the_pointer_and_leaves_body_alone():
    out = okf.mark_supersedes(NEW_PAGE, old_page="services/payments.md")
    fm, body = okf.parse_frontmatter(out)
    assert fm["supersedes"] == "services/payments.md"
    assert fm["title"] == "Payments to Invoicing (2024 correction)"
    assert "Kafka" in body


def test_mark_supersedes_output_is_still_okf_conformant():
    out = okf.mark_supersedes(NEW_PAGE, old_page="services/payments.md")
    assert okf.check_page(out) == []


def test_deprecated_and_superseded_are_independent_tags():
    """The two facts can land on the same heading (ADR 0022) — a page can be
    both Verify-drifted and human-superseded on the same section."""
    findings = [{"claim": "x", "outcome": "drifted", "section": "Invoice creation",
                "found_at": "evidence/x.java:1", "reachable_from": "evidence/y.java:2"}]
    drifted = okf.apply_findings(OLD_PAGE, findings, commit="abc")
    both = okf.apply_supersession(drifted, "Invoice creation", new_page="x.md")
    assert "[DEPRECATED]" in both and "[SUPERSEDED]" in both


# --- Ingest's gated tool: record_supersession queues, never lands ----------

@pytest.fixture
def prims(tmp_path):
    wiki, sources = tmp_path / "wiki", tmp_path / "sources"
    wiki.mkdir()
    sources.mkdir()
    (wiki / "services").mkdir()
    (wiki / "services" / "payments.md").write_text(OLD_PAGE, encoding="utf-8")
    (sources / "correction-2024.md").write_text("2024 correction doc", encoding="utf-8")
    return Primitives(LocalStore(wiki), sources)


def test_record_supersession_is_queued_not_applied(prims):
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/services/payments-2024.md",
            "content": NEW_PAGE})]),
        msg(tool_calls=[tool_call("record_supersession", {
            "old_page": "services/payments.md", "section": "Invoice creation",
            "new_page": "services/payments-2024.md"}, id="call_2")]),
        msg(content="Ingested the correction."),
    ])
    ops = Operations(prims, client, model="m")
    ops.ingest("sources/correction-2024.md")
    assert ops.pending_supersessions == [{
        "old_page": "services/payments.md", "section": "Invoice creation",
        "new_page": "services/payments-2024.md"}]
    # the old page is untouched — nothing lands without human confirmation
    assert prims.store.read("services/payments.md") == OLD_PAGE


def test_ingest_resets_pending_supersessions_between_runs(prims):
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/services/payments-2024.md", "content": NEW_PAGE})]),
        msg(content="Ingested, nothing superseded this time."),
    ])
    ops = Operations(prims, client, model="m")
    ops.pending_supersessions = [{"stale": "from a previous run"}]
    ops.ingest("sources/correction-2024.md")
    assert ops.pending_supersessions == []


# --- Router: queue, gate, deterministic apply ------------------------------

def _router(prims, responses):
    client = FakeClient(responses)
    return Router(Operations(prims, client, model="m"), prims, client, model="m")


def test_run_ingest_hands_off_proposals_to_the_router(prims):
    r = _router(prims, [
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/services/payments-2024.md", "content": NEW_PAGE})]),
        msg(tool_calls=[tool_call("record_supersession", {
            "old_page": "services/payments.md", "section": "Invoice creation",
            "new_page": "services/payments-2024.md"}, id="call_2")]),
        msg(content="Ingested."),
    ])
    r.run_ingest("sources/correction-2024.md")
    assert len(r.pending_supersessions) == 1
    assert r.pending_supersessions[0]["new_page"] == "services/payments-2024.md"


def test_apply_pending_supersessions_writes_both_pages_and_logs(prims):
    prims.store.write("services/payments-2024.md", NEW_PAGE)
    r = _router(prims, [])
    r.pending_supersessions = [{"old_page": "services/payments.md",
                               "section": "Invoice creation",
                               "new_page": "services/payments-2024.md"}]
    result = r.apply_pending_supersessions()
    assert "1 page(s)" in result
    old = prims.store.read("services/payments.md")
    assert "[SUPERSEDED] Invoice creation" in old
    fm, _ = okf.parse_frontmatter(old)
    assert fm["superseded_by"] == "services/payments-2024.md"
    new = prims.store.read("services/payments-2024.md")
    fm2, _ = okf.parse_frontmatter(new)
    assert fm2["supersedes"] == "services/payments.md"
    log = prims.store.read("log.md")
    assert "Supersession: services/payments.md" in log
    assert "wrote: services/payments.md, services/payments-2024.md" in log
    assert r.pending_supersessions == []


def test_apply_pending_supersessions_does_not_touch_status_or_badge(prims):
    prims.store.write("services/payments-2024.md", NEW_PAGE)
    prims.store.write("index.md",
                      "* \U0001F7E2 [Payments to Invoicing](/services/payments.md) - x\n")
    r = _router(prims, [])
    r.pending_supersessions = [{"old_page": "services/payments.md",
                               "section": "Invoice creation",
                               "new_page": "services/payments-2024.md"}]
    r.apply_pending_supersessions()
    fm, _ = okf.parse_frontmatter(prims.store.read("services/payments.md"))
    assert "status" not in fm
    # the badge is untouched — supersession is orthogonal to status (ADR 0022)
    assert "\U0001F7E2 [Payments to Invoicing]" in prims.store.read("index.md")


def test_apply_pending_supersessions_skips_a_missing_new_page(prims):
    r = _router(prims, [])
    r.pending_supersessions = [{"old_page": "services/payments.md",
                               "section": "Invoice creation",
                               "new_page": "services/does-not-exist.md"}]
    result = r.apply_pending_supersessions()
    assert "skipped" in result
    assert prims.store.read("services/payments.md") == OLD_PAGE  # untouched
    assert r.pending_supersessions == []


def test_apply_pending_supersessions_with_nothing_pending_is_an_error(prims):
    assert "error" in _router(prims, []).apply_pending_supersessions()


def test_query_prompt_surfaces_supersession_to_the_model():
    """ticket 10's own check: Query must be told to follow superseded_by, not
    just left to notice it unprompted while reading a page's raw frontmatter."""
    query_prompt = load_prompt("query")
    assert "superseded_by" in query_prompt
    assert "supersedes" in query_prompt


def test_record_supersession_tool_not_offered_to_query_or_lint(prims):
    client = FakeClient([  # Query must ground itself before it may answer
        msg(tool_calls=[tool_call("read_file", {"path": "wiki/services/payments.md"})]),
        msg(content="ok"),
    ])
    Operations(prims, client, model="m").query("q", open_browser=False)
    names = {t["function"]["name"] for t in client.calls[0]["tools"]}
    assert "record_supersession" not in names
