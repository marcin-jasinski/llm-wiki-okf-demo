"""Ingest-requested verification (ADR 0027): the model asks, deterministic code
runs the checks after the loop, and the findings land in the same human-gated
apply queue a `verify_page` fills — which now has to survive the turn, because
an ingest can also come from the watcher thread, outside handle() entirely.
"""

import json
from types import SimpleNamespace

import pytest

from conftest import FakeClient, msg, tool_call, verify_reply
from wikiagent.agent import Operations
from wikiagent.primitives import Primitives
from wikiagent.repl import maybe_prompt_apply, report_ingest
from wikiagent.router import Router
from wikiagent.store import LocalStore

PAGE = "---\ntype: Concept\ntitle: Leave\n---\n\n# Allowance\n\n20 days.\n"
FINDINGS = [{"claim": "20 days", "outcome": "drifted",
             "found_at": "evidence/leave-policy.md:12",
             "reachable_from": "evidence/leave-policy.md:1",
             "code_says": "25 days at evidence/leave-policy.md:12",
             "section": "Allowance"}]


@pytest.fixture
def prims(tmp_path):
    wiki, sources, evidence = (tmp_path / n for n in ("wiki", "sources", "evidence"))
    for d in (wiki, sources, evidence):
        d.mkdir()
    (sources / "onboarding.md").write_text("New joiners get 20 days.", encoding="utf-8")
    (evidence / "leave-policy.md").write_text("Annual leave: 25 days.\n", encoding="utf-8")
    return Primitives(LocalStore(wiki), sources, evidence)


def _write_call(id="call_1"):
    return tool_call("write_file", {"path": "wiki/policies/leave.md", "content": PAGE}, id=id)


def _request_call(id="call_2", page="policies/leave.md", reason="the source cites a figure"):
    return tool_call("request_verification", {"page": page, "reason": reason}, id=id)


def _ingest_client(extra_responses=()):
    """A scripted ingest that writes one page and requests a check on it."""
    return FakeClient([
        msg(tool_calls=[_write_call()]),
        msg(tool_calls=[_request_call()]),
        msg(content="Wrote policies/leave.md."),
        *extra_responses,
    ])


# The two responses one Verify Operation takes — the record_findings call and
# its closing sentence. Splatted into a script, never nested as one element.
VERIFY_REPLY = verify_reply(FINDINGS, summary="leave drifted")


# --- the tool: offered conditionally, queues without running ---------------

def test_tool_is_offered_when_auto_verify_is_on_and_evidence_configured(prims):
    client = _ingest_client(VERIFY_REPLY)
    Operations(prims, client, model="m").ingest("sources/onboarding.md")
    offered = {t["function"]["name"] for t in client.calls[0]["tools"]}
    assert "request_verification" in offered


def test_tool_is_absent_when_auto_verify_is_off(prims):
    client = _ingest_client()
    Operations(prims, client, model="m", auto_verify=False).ingest("sources/onboarding.md")
    offered = {t["function"]["name"] for t in client.calls[0]["tools"]}
    assert "request_verification" not in offered


def test_tool_is_absent_when_no_evidence_tree_is_configured(tmp_path):
    """EVIDENCE_DIR unset and AUTO_VERIFY=off are different states — nothing to
    verify against versus nothing you want to pay for — and both disable it."""
    wiki, sources = (tmp_path / n for n in ("wiki", "sources"))
    for d in (wiki, sources):
        d.mkdir()
    (sources / "onboarding.md").write_text("x", encoding="utf-8")
    bare = Primitives(LocalStore(wiki), sources)
    client = _ingest_client()
    Operations(bare, client, model="m").ingest("sources/onboarding.md")
    offered = {t["function"]["name"] for t in client.calls[0]["tools"]}
    assert "request_verification" not in offered


def test_tool_only_queues_and_says_so(prims):
    """It runs nothing inline: a Verify inside Ingest's loop would eat the
    ingest's remaining iteration budget (ADR 0018's one-page-per-call rule)."""
    ops = Operations(prims, FakeClient([]), model="m")
    result = ops._ingest_dispatch("request_verification",
                                  {"page": "policies/leave.md", "reason": "cites a figure"})
    assert "queued" in result and "not yet run" in result
    assert ops.pending_verifications == [
        {"page": "policies/leave.md", "reason": "cites a figure"}]
    assert ops.verification_records == []


# --- the drain -------------------------------------------------------------

def test_drain_runs_one_verify_per_request_after_the_loop(prims):
    client = _ingest_client(VERIFY_REPLY)
    ops = Operations(prims, client, model="m")
    report = ops.ingest("sources/onboarding.md")
    assert [r["page"] for r in ops.verification_records] == ["policies/leave.md"]
    assert ops.verification_records[0]["findings"] == FINDINGS
    # the ingest loop itself saw three turns; the last two are the Verify
    assert len(client.calls) == 5
    assert "leave drifted" in report


def test_drain_verifies_a_page_once_even_if_requested_twice(prims):
    client = FakeClient([
        msg(tool_calls=[_write_call()]),
        msg(tool_calls=[_request_call(id="call_2"), _request_call(id="call_3")]),
        msg(content="done"),
        *VERIFY_REPLY,
    ])
    ops = Operations(prims, client, model="m")
    ops.ingest("sources/onboarding.md")
    assert [r["page"] for r in ops.verification_records] == ["policies/leave.md"]


def test_drain_skips_a_page_that_was_never_written(prims):
    """The phantom-page shape (ADR 0024): a request for a page the model only
    narrated must not buy a paid Verify run to discover it isn't there."""
    client = FakeClient([
        msg(tool_calls=[_write_call()]),
        msg(tool_calls=[_request_call(page="policies/ghost.md")]),
        msg(content="done"),
    ])
    ops = Operations(prims, client, model="m")
    report = ops.ingest("sources/onboarding.md")
    assert ops.verification_records == []
    assert "policies/ghost.md: skipped" in report
    assert len(client.calls) == 3  # no Verify Operation was spent


def test_drain_writes_nothing_onto_the_page(prims):
    """Verify stays read-only; the apply gate does not move (ADR 0018)."""
    ops = Operations(prims, _ingest_client(VERIFY_REPLY), model="m")
    ops.ingest("sources/onboarding.md")
    assert prims.store.read("policies/leave.md") == PAGE


def test_the_reason_reaches_the_log(prims):
    """`reason` is never read by code — it exists so an operator can see why the
    model thought a page was worth checking (ADR 0027)."""
    ops = Operations(prims, _ingest_client(VERIFY_REPLY), model="m")
    report = ops.ingest("sources/onboarding.md")
    assert "the source cites a figure" in prims.store.read("log.md")
    assert "the source cites a figure" in report


def test_a_failing_verify_does_not_lose_the_ingest(prims):
    # The verify never calls record_findings — it just keeps talking, through
    # every nudge. That is a failed check, and the ingest that asked for it
    # still stands.
    client = _ingest_client([msg(content="I could not do it, sorry.")] * 8)
    ops = Operations(prims, client, model="m")
    report = ops.ingest("sources/onboarding.md")
    assert report.startswith("Wrote policies/leave.md.")
    assert ops.verification_records[0]["error"]


# --- the handoff and the queue's lifetime ----------------------------------

def _router(prims, client):
    return Router(Operations(prims, client, model="m"), prims, client, model="m")


def test_records_reach_the_router_queue_through_run_ingest(prims):
    r = _router(prims, _ingest_client(VERIFY_REPLY))
    r.run_ingest("sources/onboarding.md")
    assert [rec["page"] for rec in r.pending_records] == ["policies/leave.md"]


def test_the_queue_survives_a_later_router_turn(prims):
    """handle() used to clear pending_records at the top of every turn, which is
    wrong the moment ingest() can fill it from the watcher thread — the findings
    would be discarded before anyone saw a prompt for them (ADR 0027)."""
    client = _ingest_client([*VERIFY_REPLY, msg(content="hello")])
    r = _router(prims, client)
    r.run_ingest("sources/onboarding.md")          # watcher thread, outside handle()
    r.handle("what can you do?")                    # the human's next turn
    assert [rec["page"] for rec in r.pending_records] == ["policies/leave.md"]


def test_declining_the_apply_clears_the_queue(monkeypatch):
    """"n" is an answer, not a deferral: the queue outlives the turn now, so a
    kept-on-decline record re-asks after every later command forever."""
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    router = SimpleNamespace(pending_records=[{"page": "a.md", "findings": FINDINGS}],
                             apply_pending_records=lambda: "unused")
    maybe_prompt_apply(router)
    assert router.pending_records == []
    maybe_prompt_apply(router)  # a second turn must not prompt again


def test_unapplyable_records_do_not_pile_up_in_the_long_lived_queue(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: (_ for _ in ()).throw(
        AssertionError("input() should not be called")))
    router = SimpleNamespace(pending_records=[{"page": "a.md", "error": "no JSON"},
                                              {"page": "b.md", "findings": []}])
    maybe_prompt_apply(router)
    assert router.pending_records == []


# --- the watcher path, which is the point ----------------------------------

def test_watcher_report_shows_the_verification_and_leaves_it_pending(prims, capsys):
    r = _router(prims, _ingest_client(VERIFY_REPLY))
    report_ingest(r, "onboarding.md")
    out = capsys.readouterr().out
    assert "policies/leave.md: drift_detected" in out
    assert "leave drifted" in out
    # and it is still there for the human at the next prompt
    assert [rec["page"] for rec in r.pending_records] == ["policies/leave.md"]
