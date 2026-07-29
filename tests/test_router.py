"""Router seam (ADR 0008): natural language routed to Operations by the LLM,
plus the human-triggered deterministic filing of a Query answer (ADR 0006).
"""

from types import SimpleNamespace

import pytest

from wikiagent.okf import check_page
from wikiagent.primitives import Primitives
from wikiagent.repl import new_files
from wikiagent.router import MAX_HISTORY, ROUTER_TOOLS, Router
from wikiagent.store import LocalStore

from conftest import FakeClient, msg, raw_tool_call, tool_call


class StubOps:
    """Records Operation invocations; returns canned results."""

    def __init__(self):
        self.log = []

    def ingest(self, source):
        self.log.append(("ingest", source))
        return "ingested"

    def query(self, question, open_browser=True):
        self.log.append(("query", question))
        return "Alpha joins beta on gamma."

    def lint(self):
        self.log.append(("lint",))
        return "no issues"


def make_router(tmp_path, client, ops=None):
    (tmp_path / "wiki").mkdir(exist_ok=True)
    (tmp_path / "sources").mkdir(exist_ok=True)
    prims = Primitives(LocalStore(tmp_path / "wiki"), tmp_path / "sources")
    return Router(ops or StubOps(), prims, client, model="test-model")


def test_router_routes_to_lint(tmp_path):
    client = FakeClient([
        msg(tool_calls=[tool_call("lint_wiki", {})]),
        msg(content="Wiki is clean."),
    ])
    router = make_router(tmp_path, client)
    assert router.handle("please lint the wiki") == "Wiki is clean."
    assert router.ops.log == [("lint",)]


def test_router_conversation_persists_across_turns(tmp_path):
    client = FakeClient([msg(content="hi"), msg(content="again")])
    router = make_router(tmp_path, client)
    router.handle("hello")
    router.handle("more")
    # second call still sees the first exchange
    contents = [m.get("content") for m in client.calls[1]["messages"]]
    assert "hello" in contents and "hi" in contents


def test_query_sets_awaiting_save_and_last_question(tmp_path):
    client = FakeClient([msg(tool_calls=[tool_call("query_wiki", {"question": "how join?"})]),
                        msg(content="Alpha joins beta on gamma.")])
    router = make_router(tmp_path, client)
    router.handle("how join?")
    assert router.awaiting_save is True
    assert router.last_question == "how join?"
    assert router.last_answer == "Alpha joins beta on gamma."


def test_awaiting_save_resets_on_next_non_query_turn(tmp_path):
    client = FakeClient([
        msg(tool_calls=[tool_call("query_wiki", {"question": "how join?"})]),
        msg(content="Alpha joins beta on gamma."),
        msg(content="hi"),
    ])
    router = make_router(tmp_path, client)
    router.handle("how join?")
    router.handle("hello")
    assert router.awaiting_save is False


def test_file_last_answer_writes_conformant_page(tmp_path):
    client = FakeClient([msg(tool_calls=[tool_call("query_wiki", {"question": "How does alpha join beta?"})]),
                        msg(content="Alpha joins beta on gamma.")])
    router = make_router(tmp_path, client)
    router.handle("How does alpha join beta?")
    result = router.file_last_answer()
    assert result == "filed the answer at wiki/query-answers/how-does-alpha-join-beta.md"
    page = (tmp_path / "wiki" / "query-answers" / "how-does-alpha-join-beta.md").read_text(encoding="utf-8")
    assert check_page(page) == []
    # ADR 0006/0014: body is the shown answer verbatim
    assert "Alpha joins beta on gamma." in page
    assert router.awaiting_save is False


def test_file_last_answer_adds_index_entry(tmp_path):
    client = FakeClient([msg(tool_calls=[tool_call("query_wiki", {"question": "How does alpha join beta?"})]),
                        msg(content="Alpha joins beta on gamma.")])
    router = make_router(tmp_path, client)
    (tmp_path / "wiki" / "index.md").write_text("# Index\n", encoding="utf-8")
    router.handle("How does alpha join beta?")
    router.file_last_answer()
    index = (tmp_path / "wiki" / "index.md").read_text(encoding="utf-8")
    assert "query-answers/how-does-alpha-join-beta.md" in index


def test_file_last_answer_without_prior_query_errors(tmp_path):
    router = make_router(tmp_path, FakeClient([]))
    result = router.file_last_answer()
    assert "error" in result.lower()
    assert router.prims.store.walk() == []


def test_file_answer_tool_no_longer_offered():
    names = [t["function"]["name"] for t in ROUTER_TOOLS]
    assert "file_answer" not in names


def test_watcher_ingest_note_reaches_next_turn(tmp_path):
    client = FakeClient([msg(content="Yes, that one finished — 2 pages were created.")])
    router = make_router(tmp_path, client)
    router.note_watcher_ingest("runbook.docx", "Ingested runbook.docx into 2 pages.")
    router.handle("Are you still ingesting docs?")
    contents = [m.get("content") for m in client.calls[0]["messages"]]
    assert any("runbook.docx" in (c or "") for c in contents)
    # a status question must not re-trigger a fresh ingest
    assert router.ops.log == []


def test_watcher_notes_only_consumed_once(tmp_path):
    client = FakeClient([msg(content="ok"), msg(content="ok again")])
    router = make_router(tmp_path, client)
    router.note_watcher_ingest("a.docx", "Ingested a.docx into 1 page.")
    router.handle("first turn")
    assert router.watcher_notes == []
    router.handle("second turn")
    # the note is folded in once and then just persists as normal history —
    # it must not be duplicated on the second turn
    contents = [m.get("content") for m in client.calls[1]["messages"]]
    assert sum("a.docx" in (c or "") for c in contents) == 1


def test_new_files_detects_only_additions(tmp_path):
    (tmp_path / "old.txt").write_text("x", encoding="utf-8")
    seen = set(new_files(tmp_path, set()))
    assert seen == {"old.txt"}
    (tmp_path / "fresh.txt").write_text("y", encoding="utf-8")
    assert new_files(tmp_path, seen) == ["fresh.txt"]
    assert new_files(tmp_path, seen | {"fresh.txt"}) == []


# --- the reported bug: a save prompt with no document behind it ---

class EmptyAnswerOps(StubOps):
    """A Query that produced no answer — what a weak model's turn amounts to."""

    def __init__(self, answer):
        super().__init__()
        self.answer = answer

    def query(self, question, open_browser=True):
        self.log.append(("query", question))
        return self.answer


@pytest.mark.parametrize("answer", [
    "", None, "   ",
    "stopped: iteration limit reached without a final answer",
    "error: LLM returned empty response (no choices).",
])
def test_query_that_produced_nothing_does_not_arm_the_save_prompt(tmp_path, answer):
    client = FakeClient([msg(tool_calls=[tool_call("query_wiki", {"question": "q"})]),
                         msg(content="I could not answer that.")])
    router = make_router(tmp_path, client, ops=EmptyAnswerOps(answer))
    router.handle("q")
    assert router.awaiting_save is False
    # and filing anyway is refused rather than writing an empty page
    assert router.file_last_answer().startswith("error:")
    assert not [p for p in router.prims.store.walk() if p.startswith("query-answers/")]


def test_query_wiki_without_a_question_is_an_error_not_a_crash(tmp_path):
    client = FakeClient([msg(tool_calls=[raw_tool_call("query_wiki", "{}")]),
                         msg(content="I need a question.")])
    router = make_router(tmp_path, client)
    assert router.handle("...") == "I need a question."
    assert router.ops.log == []


def test_zero_argument_router_tool_with_empty_arguments_string(tmp_path):
    client = FakeClient([msg(tool_calls=[raw_tool_call("lint_wiki", "")]),
                         msg(content="Wiki is clean.")])
    router = make_router(tmp_path, client)
    assert router.handle("lint it") == "Wiki is clean."
    assert router.ops.log == [("lint",)]


def test_history_is_capped_and_stays_a_valid_conversation(tmp_path):
    # Unbounded, the running history re-sends every ingest report and query
    # answer on every turn — cost grows quadratically over a session.
    client = FakeClient([msg(content=f"reply {i}") for i in range(60)])
    router = make_router(tmp_path, client)
    for i in range(60):
        router.handle(f"turn {i}")
    assert len(router.messages) <= MAX_HISTORY + 3
    assert router.messages[0]["role"] == "system"          # prompt survives trimming
    assert router.messages[1]["role"] != "tool"            # no orphaned tool result
    assert "turn 59" in [m.get("content") for m in router.messages]


def test_history_trim_never_orphans_a_tool_result(tmp_path):
    # A `tool` message whose assistant tool_calls turn was trimmed away is an
    # invalid conversation and the API rejects the whole request.
    client = FakeClient([r for _ in range(60) for r in (
        msg(tool_calls=[tool_call("lint_wiki", {})]), msg(content="linted"))])
    router = make_router(tmp_path, client)
    for i in range(60):
        router.handle(f"lint {i}")
    seen_tool_call_ids = set()
    for m in router.messages:
        for c in m.get("tool_calls") or []:
            seen_tool_call_ids.add(c["id"])
        if m["role"] == "tool":
            assert m["tool_call_id"] in seen_tool_call_ids
