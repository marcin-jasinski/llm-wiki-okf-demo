"""Verify Operation: the evidence sandbox root, the finding record, and the
deterministic apply step (ADR 0018, ADR 0019, ADR 0026)."""

import pytest

from conftest import FakeClient, msg, tool_call, verify_reply
from wikiagent import okf
from wikiagent.agent import Operations, clean_findings, git_head
from wikiagent.primitives import GREP_MAX_HITS, Primitives, SandboxError
from wikiagent.store import LocalStore

PAGE = """\
---
type: Concept
title: Payments to Invoicing
description: How a payment becomes an invoice.
---

# Invoice creation

Payments calls POST /api/v1/invoices synchronously on capture.

# Capture rules

A capture is refused unless the payment is AUTHORISED.
"""

FINDINGS = [
    {"claim": "Payments calls POST /api/v1/invoices synchronously",
     "outcome": "drifted", "found_at": "evidence/legacy/InvoiceRestClient.java:19",
     "reachable_from": "nothing — class is @Deprecated with no call sites",
     "code_says": "publishes InvoiceRequestedEvent at evidence/PaymentService.java:59",
     "section": "Invoice creation"},
    {"claim": "A capture is refused unless AUTHORISED", "outcome": "confirmed",
     "found_at": "evidence/PaymentService.java:47",
     "reachable_from": "evidence/PaymentController.java:52"},
]


@pytest.fixture
def prims(tmp_path):
    wiki, sources, evidence = (tmp_path / n for n in ("wiki", "sources", "evidence"))
    for d in (wiki, sources, evidence):
        d.mkdir()
    (evidence / "PaymentService.java").write_text("class PaymentService {}\n", encoding="utf-8")
    (wiki / "services").mkdir()
    (wiki / "services" / "payments.md").write_text(PAGE, encoding="utf-8")
    return Primitives(LocalStore(wiki), sources, evidence)


# --- the evidence tree is real, and read-only ----------------------------

def test_reads_evidence_tree(prims):
    assert "PaymentService" in prims.read_file("evidence/PaymentService.java")


def test_write_file_cannot_reach_the_evidence_tree(prims, tmp_path):
    # A rootless/read-only-rooted write is redirected INTO the wiki rather than
    # rejected (ADR 0024) — the guarantee that matters is that the evidence tree
    # on disk is untouched, not that an error was raised.
    prims.write_file("evidence/PaymentService.java", "hacked")
    assert (tmp_path / "evidence" / "PaymentService.java").read_text() == "class PaymentService {}\n"
    assert (tmp_path / "wiki" / "evidence" / "PaymentService.java").read_text() == "hacked"


def test_grep_searches_the_evidence_tree(prims):
    hits = prims.grep("PaymentService", root="evidence")
    assert hits == ["evidence/PaymentService.java:1:class PaymentService {}"]


def test_evidence_tree_unconfigured_is_a_clear_error(tmp_path):
    p = Primitives(LocalStore(tmp_path), tmp_path)
    with pytest.raises(SandboxError, match="EVIDENCE_DIR"):
        p.read_file("evidence/whatever.java")


def test_recursive_list_dir_returns_the_subtree_in_one_call(prims, tmp_path):
    deep = tmp_path / "evidence" / "com" / "meridian"
    deep.mkdir(parents=True)
    (deep / "Payment.java").write_text("//", encoding="utf-8")
    assert prims.list_dir("evidence", recursive=True) == [
        "PaymentService.java", "com/", "com/meridian/", "com/meridian/Payment.java"]


def test_grep_truncation_announces_itself(prims, tmp_path):
    (tmp_path / "evidence" / "big.java").write_text("x\n" * (GREP_MAX_HITS + 5), encoding="utf-8")
    hits = prims.grep("x", root="evidence")
    assert len(hits) == GREP_MAX_HITS + 1
    assert "TRUNCATED" in hits[-1]


# --- the finding record ---------------------------------------------------

@pytest.mark.parametrize("outcome", ["confirmed", "drifted", "unreachable"])
def test_uncited_claims_are_downgraded_to_undetermined(outcome):
    """Reachability is enforced by the schema, not the prompt (ADR 0018): a
    finding that asserts confirmed/drifted/unreachable without both citations
    is not trustworthy and must not be believed as-is."""
    assert clean_findings([{"outcome": outcome, "claim": "x"}])[0]["outcome"] \
        == "undetermined"


def test_a_fully_cited_outcome_is_kept():
    assert clean_findings([
        {"outcome": "unreachable", "found_at": "evidence/x.py:1",
         "reachable_from": "nothing — dead code"}])[0]["outcome"] == "unreachable"


def test_findings_that_are_not_a_list_are_rejected(prims):
    """The tool schema asks for an array; a weak model sends the JSON-encoded
    string of one. That is a call to resend, never a verification with no
    findings — which would read as 'nothing wrong with this page'."""
    client = FakeClient([
        msg(tool_calls=[tool_call("record_findings",
                                  {"findings": "[]", "summary": "s"})]),
        *verify_reply(FINDINGS),
    ])
    record = Operations(prims, client, model="m").verify("services/payments.md")
    assert len(record["findings"]) == 2
    resent = [m["content"] for m in client.calls[-1]["messages"] if m.get("role") == "tool"]
    assert resent[0].startswith("error:")


def test_a_verify_that_never_records_is_an_error_not_an_empty_pass(prims):
    """A model that narrates its findings instead of calling record_findings has
    failed the verification. Returning a finding-less record instead would make
    the page read as checked and clean."""
    client = FakeClient([msg(content="Everything looks fine to me.")] * 8)
    record = Operations(prims, client, model="m").verify("services/payments.md")
    assert "record_findings" in record["error"]


def test_verify_stamps_page_and_commit(prims):
    client = FakeClient(verify_reply(FINDINGS, summary="ok"))
    ops = Operations(prims, client, model="m")
    record = ops.verify("wiki/services/payments.md")
    assert record["page"] == "services/payments.md"
    assert record["commit"] == "unknown"  # tmp_path is not a git repo
    assert len(record["findings"]) == 2
    assert record["summary"] == "ok"


def test_verify_has_no_write_tool(prims):
    """Read-only by tool omission, not by asking the model nicely (ADR 0018).
    record_findings is offered, but it only queues a record for the human-gated
    apply step — it touches no page."""
    client = FakeClient(verify_reply([]))
    Operations(prims, client, model="m").verify("services/payments.md")
    offered = {t["function"]["name"] for t in client.calls[0]["tools"]}
    assert "write_file" not in offered and "append_log" not in offered


def test_verify_reaches_the_evidence_tree_through_the_tool_loop(prims):
    """The dispatch seam: grep(root='evidence') and recursive list_dir must
    actually reach the evidence tree when the model asks for them, not just when
    tests call the primitives directly."""
    client = FakeClient([
        msg(tool_calls=[tool_call("list_dir", {"path": "evidence", "recursive": True})]),
        msg(tool_calls=[tool_call("grep", {"pattern": "PaymentService", "root": "evidence"},
                                  id="call_2")]),
        *verify_reply([]),
    ])
    Operations(prims, client, model="m").verify("services/payments.md")
    tool_results = [m["content"] for m in client.calls[-1]["messages"]
                    if m.get("role") == "tool"]
    assert "PaymentService.java" in tool_results[0]
    assert "evidence/PaymentService.java:1:" in tool_results[1]


def test_verify_all_gives_each_page_its_own_call(prims):
    (prims.store.root / "services" / "billing.md").write_text(
        "---\ntype: Concept\n---\n\nx\n", encoding="utf-8")
    client = FakeClient(verify_reply([]) + verify_reply([]))
    records = Operations(prims, client, model="m").verify_all()
    assert [r["page"] for r in records] == ["services/billing.md", "services/payments.md"]
    assert len(client.calls) == 4  # two turns each, and neither page shares a loop


# --- status rollup --------------------------------------------------------

@pytest.mark.parametrize("outcomes,expected", [
    (["confirmed", "confirmed"], "active"),
    (["confirmed", "drifted"], "drift_detected"),
    (["confirmed", "unreachable"], "drift_detected"),
    (["confirmed", "undetermined"], "unverified"),
    (["undetermined"], "unverified"),
    ([], "unverified"),
])
def test_page_status_is_worst_wins(outcomes, expected):
    assert okf.page_status([{"outcome": o} for o in outcomes]) == expected


def test_verify_never_produces_deprecated():
    """`deprecated` is a human judgment, never an agent one (ADR 0019)."""
    every = [{"outcome": o} for o in okf.OUTCOMES]
    assert okf.page_status(every) != "deprecated"


# --- deterministic apply --------------------------------------------------

def test_apply_sets_frontmatter_and_appends_verification():
    out = okf.apply_findings(PAGE, FINDINGS, commit="3f9a1c2e8b")
    fm, body = okf.parse_frontmatter(out)
    assert fm["status"] == "drift_detected"
    assert fm["verified_against"] == "3f9a1c2e8b"
    assert fm["title"] == "Payments to Invoicing"  # existing keys survive
    assert "# Verification" in body
    assert "evidence/PaymentService.java:59" in body


def test_apply_marks_the_named_section_only():
    body = okf.apply_findings(PAGE, FINDINGS, commit="abc")
    assert "# [DEPRECATED] Invoice creation" in body
    assert "# Capture rules" in body and "[DEPRECATED] Capture rules" not in body


def test_apply_does_not_deprecate_a_section_a_confirmed_finding_names():
    """A `confirmed` finding names the section it CONCERNS, not one it supersedes.

    Marking it [DEPRECATED] would collapse confirmed into drifted (ADR 0018) and
    stamp a page as stale exactly where it is still true — the demo's control
    claim, whose whole job is to show the tool doesn't cry wolf.
    """
    confirmed = [{**FINDINGS[1], "section": "Capture rules"}]
    out = okf.apply_findings(PAGE, confirmed, commit="abc")
    assert "# Capture rules" in out and "[DEPRECATED]" not in out
    assert "concerns section: Capture rules" in out


def test_apply_deprecates_a_section_an_unreachable_finding_names():
    unreachable = [{**FINDINGS[0], "outcome": "unreachable"}]
    out = okf.apply_findings(PAGE, unreachable, commit="abc")
    assert "# [DEPRECATED] Invoice creation" in out
    assert "supersedes section: Invoice creation" in out


def test_apply_never_removes_the_superseded_prose():
    """The stale claim stays verbatim — a retriever surfacing it undecorated is
    the contrast the demo is built on (ADR 0019)."""
    out = okf.apply_findings(PAGE, FINDINGS, commit="abc")
    assert "Payments calls POST /api/v1/invoices synchronously on capture." in out


def test_reapplying_replaces_rather_than_stacks():
    once = okf.apply_findings(PAGE, FINDINGS, commit="abc")
    twice = okf.apply_findings(once, FINDINGS, commit="def")
    assert twice.count("# Verification") == 1
    assert twice.count("[DEPRECATED] Invoice creation") == 1
    assert "def" in twice and "abc" not in twice


def test_apply_output_is_still_okf_conformant():
    assert okf.check_page(okf.apply_findings(PAGE, FINDINGS, commit="abc")) == []


# --- embedded evidence excerpts (ADR 0023 part A) --------------------------

def test_apply_embeds_an_excerpt_for_a_resolvable_citation(tmp_path):
    (tmp_path / "PaymentController.java").write_text(
        "\n".join(f"line {n}" for n in range(1, 100)) + "\n", encoding="utf-8")
    findings = [{"claim": "x", "outcome": "confirmed",
                "found_at": "evidence/PaymentController.java:52",
                "reachable_from": "evidence/PaymentController.java:52"}]
    out = okf.apply_findings(PAGE, findings, commit="abc", evidence_dir=tmp_path)
    assert "```java" in out
    assert "line 52" in out
    assert "line 49" in out and "line 55" in out  # +/- the excerpt window
    assert "line 48" not in out and "line 56" not in out  # window doesn't over-reach


def test_apply_degrades_visibly_on_a_line_that_does_not_resolve(tmp_path):
    (tmp_path / "PaymentController.java").write_text("only one line\n", encoding="utf-8")
    findings = [{"claim": "x", "outcome": "confirmed",
                "found_at": "evidence/PaymentController.java:52",
                "reachable_from": "evidence/PaymentController.java:1"}]
    out = okf.apply_findings(PAGE, findings, commit="abc", evidence_dir=tmp_path)
    assert "excerpt unavailable" in out
    # the finding itself is kept, not dropped, on a bad citation
    assert "documented behaviour found at: evidence/PaymentController.java:52" in out


def test_apply_no_excerpt_for_a_reachable_from_with_no_citation():
    # the "unreachable" case names no file:line at all — nothing to excerpt,
    # and that is not the same as a bad citation, so no marker either
    findings = [{**FINDINGS[0], "reachable_from": "nothing — dead code, no callers"}]
    out = okf.apply_findings(PAGE, findings, commit="abc")
    assert "excerpt unavailable" not in out


def test_apply_without_an_evidence_dir_renders_plain_citations_only():
    out = okf.apply_findings(PAGE, FINDINGS, commit="abc")
    assert "```" not in out
    assert "excerpt unavailable" not in out


# --- the human-gated apply seam (Router) ----------------------------------

def _router(prims, responses):
    from wikiagent.router import Router
    client = FakeClient(responses)
    return Router(Operations(prims, client, model="m"), prims, client, model="m")


def test_verify_page_queues_findings_without_writing(prims):
    r = _router(prims, [msg(tool_calls=[tool_call("verify_page",
                                                  {"page": "services/payments.md"})]),
                        *verify_reply(FINDINGS),
                        msg(content="done")])
    r.handle("verify the payments page")
    assert [rec["page"] for rec in r.pending_records] == ["services/payments.md"]
    assert prims.store.read("services/payments.md") == PAGE  # nothing written yet


def test_two_verify_page_calls_in_one_turn_both_stay_pending(prims):
    """A turn asking to verify two pages calls verify_page twice; the second
    call must not clobber the first's queued findings before the apply step
    sees them."""
    (prims.store.root / "services" / "billing.md").write_text(
        "---\ntype: Concept\n---\n\nx\n", encoding="utf-8")
    r = _router(prims, [
        msg(tool_calls=[tool_call("verify_page", {"page": "services/payments.md"},
                                  id="call_1"),
                        tool_call("verify_page", {"page": "services/billing.md"},
                                  id="call_2")]),
        *verify_reply(FINDINGS),
        *verify_reply([]),
        msg(content="done"),
    ])
    r.handle("verify the payments and billing pages")
    assert [rec["page"] for rec in r.pending_records] == [
        "services/payments.md", "services/billing.md"]


def test_apply_writes_the_page_and_logs_it(prims):
    r = _router(prims, [])
    r.pending_records = [{"page": "services/payments.md", "commit": "abc",
                          "findings": FINDINGS}]
    assert "1 page(s)" in r.apply_pending_records()
    page = prims.store.read("services/payments.md")
    assert "[DEPRECATED] Invoice creation" in page
    assert "status: drift_detected" in page
    log = prims.store.read("log.md")
    assert "Verification: services/payments.md" in log
    # ticket 14: the log entry is derived from what write_file actually did,
    # not from a model claim — there is no model in this deterministic path.
    assert "wrote: services/payments.md" in log
    assert r.pending_records == []


def test_apply_refreshes_the_catalog_badge_in_place(prims):
    """ADR 0023 part B: a re-verify that flips status must flip the catalog
    badge too, touching only that one entry's badge — not its position or text."""
    prims.store.write(
        "index.md",
        "# Services\n\n"
        "* \U0001F7E2 [Payments to Invoicing](/services/payments.md) - "
        "How a payment becomes an invoice.\n")
    r = _router(prims, [])
    r.pending_records = [{"page": "services/payments.md", "commit": "abc",
                          "findings": FINDINGS}]
    r.apply_pending_records()
    index = prims.store.read("index.md")
    assert ("* \U0001F534 [Payments to Invoicing](/services/payments.md) - "
           "How a payment becomes an invoice.") in index


def test_apply_skips_records_that_failed_to_parse(prims):
    r = _router(prims, [])
    r.pending_records = [{"page": "services/payments.md", "commit": "abc",
                          "error": "no JSON", "findings": []}]
    assert "skipped" in r.apply_pending_records()
    assert prims.store.read("services/payments.md") == PAGE


def test_apply_with_nothing_pending_is_an_error(prims):
    assert "error" in _router(prims, []).apply_pending_records()


def test_git_head_of_a_non_repo_is_unknown(tmp_path):
    assert git_head(tmp_path) == "unknown"
    assert git_head(None) == "unknown"


def test_git_head_reads_a_loose_ref(tmp_path):
    git = tmp_path / ".git" / "refs" / "heads"
    git.mkdir(parents=True)
    (git / "main").write_text("3f9a1c2e8b9d4e5f\n", encoding="utf-8")
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    assert git_head(tmp_path) == "3f9a1c2e8b"


def test_git_head_searches_upward_from_a_subdirectory(tmp_path):
    # EVIDENCE_DIR normally points at a service or module directory, not the repo
    # root — a subdirectory is at its repository's commit, so stamping it
    # "unknown" would leave every finding unattributable
    git = tmp_path / ".git" / "refs" / "heads"
    git.mkdir(parents=True)
    (git / "main").write_text("3f9a1c2e8b9d4e5f\n", encoding="utf-8")
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    module = tmp_path / "services" / "payments"
    module.mkdir(parents=True)
    assert git_head(module) == "3f9a1c2e8b"


def test_excerpt_refuses_a_citation_that_escapes_the_evidence_tree(tmp_path):
    # The citation is model output, and this is the one evidence read that does
    # not go through the Primitives sandbox.
    evidence = tmp_path / "evidence"
    (evidence / "svc").mkdir(parents=True)
    (evidence / "svc" / "app.java").write_text("line one\nline two\n", encoding="utf-8")
    (tmp_path / "secrets.env").write_text("OPENROUTER_API_KEY=sk-real\n", encoding="utf-8")
    out = okf._evidence_excerpt(evidence, "evidence/../secrets.env:1")
    assert "sk-real" not in out
    assert "outside evidence/" in out
    # a legitimate citation still resolves
    assert "line two" in okf._evidence_excerpt(evidence, "evidence/svc/app.java:2")


def test_excerpt_of_a_binary_evidence_document_says_why(tmp_path):
    """ADR 0026: an evidence tree may hold .docx. `_read_local`'s conversion is
    a Primitives method and this read goes straight to disk, so the excerpt has
    to degrade — visibly, and saying the real reason (ADR 0023)."""
    (tmp_path / "handbook.docx").write_bytes(b"PK\x03\x04\xff\xfe binary")
    out = okf._evidence_excerpt(tmp_path, "evidence/handbook.docx:3")
    assert "excerpt unavailable" in out and "not plain text" in out


def test_evidence_dir_accepts_the_old_code_dir_setting(monkeypatch, tmp_path):
    """A rename that silently disables Verify in an existing .env is worse than
    a redundant setting (ADR 0026)."""
    from wikiagent.config import load_settings
    # Hermetic: load_settings() calls load_dotenv(), which reads the developer's
    # real .env and puts EVIDENCE_DIR back after the delenv below. This test is
    # about the precedence rule, not about reading a file — so whether the
    # machine running it happens to set the new name must not decide the result.
    monkeypatch.setattr("wikiagent.config.load_dotenv", lambda *a, **k: None)
    for var in ("EVIDENCE_DIR", "DOMAIN_DIR"):
        monkeypatch.delenv(var, raising=False)
    for var, value in (("WIKI_DIR", str(tmp_path)), ("RAW_SOURCES_DIR", str(tmp_path)),
                       ("MODEL_NAME", "m"), ("CODE_DIR", str(tmp_path / "legacy"))):
        monkeypatch.setenv(var, value)
    assert load_settings().evidence_dir == tmp_path / "legacy"
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "current"))
    assert load_settings().evidence_dir == tmp_path / "current"  # the new name wins


@pytest.mark.parametrize("outcome", ["confirmed", "drifted", "unreachable"])
def test_a_citation_that_says_nothing_was_found_is_not_a_citation(outcome):
    """Observed live on a 9B: `drifted` with found_at "not found in evidence/".
    Absence is not contradiction and not dead code — it is undetermined. A page
    marked drift_detected on a claim nobody located sends a human to fix
    something that may be perfectly fine."""
    assert clean_findings([{"claim": "x", "outcome": outcome,
                            "found_at": "not found in evidence/",
                            "reachable_from": "no evidence anywhere"}])[0]["outcome"] \
        == "undetermined"


@pytest.mark.parametrize("name,args", [
    ("read_file", {"path": "sources/design.docx"}),
    ("read_file", {"path": "/sources/design.docx"}),
    ("list_dir", {"path": "sources"}),
    ("grep", {"pattern": "invoice", "root": "sources"}),
])
def test_verify_cannot_read_the_raw_sources(prims, name, args):
    """A page checked against the document it was written from is checked
    against itself. Measured on a 9B: two pages came back `active` with every
    citation pointing at a .docx in sources/ — confirmations confirming nothing."""
    client = FakeClient([
        msg(tool_calls=[tool_call(name, args)]),
        *verify_reply([]),
    ])
    Operations(prims, client, model="m").verify("services/payments.md")
    first = [m["content"] for m in client.calls[-1]["messages"] if m.get("role") == "tool"][0]
    assert first.startswith("error:") and "sources/" in first


def test_verify_still_reaches_the_evidence_tree(prims):
    """The sources/ guard must not touch evidence/ — that is the whole job."""
    client = FakeClient([
        msg(tool_calls=[tool_call("grep", {"pattern": "PaymentService", "root": "evidence"})]),
        *verify_reply([]),
    ])
    Operations(prims, client, model="m").verify("services/payments.md")
    first = [m["content"] for m in client.calls[-1]["messages"] if m.get("role") == "tool"][0]
    assert "evidence/PaymentService.java:1:" in first


# --- the excerpt budget ----------------------------------------------------

def _cited(n, outcome="confirmed"):
    return {"claim": f"c{n}", "outcome": outcome, "section": "",
            "found_at": f"evidence/f{n}.java:2", "reachable_from": f"evidence/f{n}.java:2"}


def test_excerpts_are_capped_per_page(tmp_path):
    """One live page came back with thirty code blocks, burying the documentation
    under a partial copy of the source tree."""
    for n in range(10):
        (tmp_path / f"f{n}.java").write_text("a\nb\nc\n", encoding="utf-8")
    out = okf.render_verification([_cited(n) for n in range(10)], commit="abc",
                                  when="2026-08-04", status="active",
                                  evidence_dir=tmp_path)
    assert out.count("```java") == okf.MAX_EXCERPT_FINDINGS * 2
    # every finding still carries its citation — the cap hides quotes, not evidence
    assert all(f"evidence/f{n}.java:2" in out for n in range(10))
    assert "Code excerpts shown for 4 of 10 findings" in out


def test_the_excerpt_budget_goes_to_drift_first(tmp_path):
    """Spending it in document order would quote the confirmations and drop the
    one drifted finding the whole verification is about. Findings still RENDER in
    the page's own order — priority decides which are quoted, not where."""
    for n in range(6):
        (tmp_path / f"f{n}.java").write_text(f"x\nclass F{n} {{}}\ny\n", encoding="utf-8")
    findings = [_cited(n) for n in range(5)] + [_cited(5, "drifted")]
    out = okf.render_verification(findings, commit="abc", when="2026-08-04",
                                  status="drift_detected", evidence_dir=tmp_path)
    assert out.count("```java") == okf.MAX_EXCERPT_FINDINGS * 2
    assert "class F5" in out, "the drifted finding must be quoted"
    # and two of the five confirmed ones lost their quote to it
    unquoted = [n for n in range(5) if f"class F{n}" not in out]
    assert len(unquoted) == 2


def test_no_budget_note_when_everything_is_excerpted(tmp_path):
    (tmp_path / "f0.java").write_text("a\nb\nc\n", encoding="utf-8")
    out = okf.render_verification([_cited(0)], commit="abc", when="2026-08-04",
                                  status="active", evidence_dir=tmp_path)
    assert "Code excerpts shown for" not in out


def test_no_budget_note_on_a_page_that_quoted_nothing(tmp_path):
    """All-undetermined findings cite no file:line, so nothing is quoted.
    Announcing "excerpts shown for 4 of 6" over a page with no code on it is the
    note lying about its own page (seen live on the incident page)."""
    findings = [{"claim": f"c{n}", "outcome": "undetermined",
                 "found_at": "not found in evidence/",
                 "reachable_from": "no evidence anywhere"} for n in range(6)]
    out = okf.render_verification(findings, commit="abc", when="2026-08-04",
                                  status="unverified", evidence_dir=tmp_path)
    assert "```" not in out
    assert "Code excerpts shown for" not in out


def test_the_note_counts_what_was_quoted_not_what_was_budgeted(tmp_path):
    """Only two of the four budgeted findings resolve to a real file."""
    for n in (0, 1):
        (tmp_path / f"f{n}.java").write_text("a\nb\nc\n", encoding="utf-8")
    findings = [_cited(n) for n in range(2)] + [
        {"claim": "x", "outcome": "confirmed", "found_at": "not found in evidence/",
         "reachable_from": "none"} for _ in range(6)]
    out = okf.render_verification(findings, commit="abc", when="2026-08-04",
                                  status="active", evidence_dir=tmp_path)
    assert "Code excerpts shown for 2 of 8 findings" in out
