"""Operation tool-loop seam (ticket 08), against a scripted fake LLM client.

Behavior under test: the inner loop executes the LLM's tool calls through
the primitives and returns the final answer; Query is read-only (ADR 0006);
AGENTS.md is folded into the system prompt when present.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from wikiagent.agent import (MAX_ITERATIONS, MAX_NUDGES, Operations,
                             ensure_index_entries, refresh_index_badges,
                             render_answer_html)
from wikiagent.primitives import Primitives
from wikiagent.store import LocalStore

from conftest import FakeClient, msg, raw_tool_call, tool_call


@pytest.fixture
def wiki(tmp_path):
    (tmp_path / "wiki").mkdir()
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "a.txt").write_text("alpha beta", encoding="utf-8")
    return tmp_path


def make_ops(wiki, client):
    prims = Primitives(LocalStore(wiki / "wiki"), wiki / "sources")
    return Operations(prims, client, model="test-model")


def test_ingest_executes_tool_calls_and_returns_summary(wiki):
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/concepts/alpha.md",
            "content": "---\ntype: Concept\n---\nalpha\n"})]),
        msg(content="Ingested a.txt into 1 page."),
    ])
    result = make_ops(wiki, client).ingest("sources/a.txt")
    assert result.startswith("Ingested a.txt into 1 page.")
    assert (wiki / "wiki" / "concepts" / "alpha.md").exists()
    # tool results were fed back to the LLM
    roles = [m["role"] for m in client.calls[-1]["messages"]]
    assert roles.count("tool") == 2


def test_ingest_nudges_past_narration_without_a_write(wiki):
    # Weak model announces the next step instead of doing it (no tool_calls) —
    # ingest must not accept that as a finished operation.
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        msg(content="I have read the source. I will now ingest it into the wiki."),
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/concepts/alpha.md",
            "content": "---\ntype: Concept\n---\nalpha\n"})]),
        msg(content="Ingested a.txt into 1 page."),
    ])
    result = make_ops(wiki, client).ingest("sources/a.txt")
    assert result.startswith("Ingested a.txt into 1 page.")
    assert (wiki / "wiki" / "concepts" / "alpha.md").exists()


def test_ingest_nudges_past_a_write_that_failed(wiki):
    # The phantom-page bug (ADR 0024): the model DID call write_file, the call
    # was rejected, and it closed with a confident success report. A rejected
    # call must not satisfy required_tool.
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/log.md", "content": "nope"})]),   # append-only -> error
        msg(content="I have created concepts/alpha.md."),   # the lie
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/concepts/alpha.md",
            "content": "---\ntype: Concept\n---\nalpha\n"})]),
        msg(content="Ingested a.txt into 1 page."),
    ])
    result = make_ops(wiki, client).ingest("sources/a.txt")
    assert result.startswith("Ingested a.txt into 1 page.")
    assert (wiki / "wiki" / "concepts" / "alpha.md").exists()


def test_query_has_no_write_tool(wiki):
    (wiki / "wiki" / "index.md").write_text("* [Alpha](/concepts/alpha.md)", encoding="utf-8")
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "wiki/index.md"})]),
        msg(content="The answer."),
    ])
    answer = make_ops(wiki, client).query("what is alpha?", open_browser=False)
    assert answer == "The answer."
    names = [t["function"]["name"] for t in client.calls[0]["tools"]]
    assert "write_file" not in names
    assert "fetch_url" not in names  # scope creep vs README (only ingest fetches)
    assert "read_file" in names and "grep" in names


def test_query_nudges_past_an_answer_that_read_nothing(wiki):
    # Observed live: the model ends the turn with no tool_calls — a refusal, an
    # empty string, or a question back at the user — against a wiki that holds
    # the page. An answer grounded in nothing must not count as a finished Query.
    (wiki / "wiki" / "index.md").write_text("* [Alpha](/concepts/alpha.md)", encoding="utf-8")
    client = FakeClient([
        msg(content="The wiki does not seem to contain that information."),
        msg(tool_calls=[tool_call("read_file", {"path": "wiki/index.md"})]),
        msg(content="Alpha is catalogued at /concepts/alpha.md."),
    ])
    answer = make_ops(wiki, client).query("what is alpha?", open_browser=False)
    assert answer == "Alpha is catalogued at /concepts/alpha.md."


def test_lint_has_write_tool(wiki):
    client = FakeClient([msg(content="No issues.")])
    make_ops(wiki, client).lint()
    names = [t["function"]["name"] for t in client.calls[0]["tools"]]
    assert "write_file" in names
    assert "fetch_url" not in names  # lint stays inside the wiki


def test_lint_feeds_conformance_problems_into_prompt(wiki):
    (wiki / "wiki" / "bad.md").write_text("no frontmatter here", encoding="utf-8")
    (wiki / "wiki" / "AGENTS.md").write_text("just conventions", encoding="utf-8")
    client = FakeClient([msg(content="Fixed.")])
    make_ops(wiki, client).lint()
    user_msg = client.calls[0]["messages"][1]["content"]
    assert "bad.md" in user_msg  # the mechanical scan surfaced it
    assert "AGENTS.md" not in user_msg  # exempt from conformance


def test_bad_tool_call_reports_error_to_llm_not_crash(wiki):
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file", {"path": "wiki/../a.txt", "content": "x"})]),
        msg(content="Understood, cannot write there."),
    ])
    result = make_ops(wiki, client).lint()
    assert result == "Understood, cannot write there."
    tool_msg = [m for m in client.calls[-1]["messages"] if m["role"] == "tool"][0]
    assert "error" in tool_msg["content"].lower()


def test_agents_md_folded_into_system_prompt(wiki):
    (wiki / "wiki" / "AGENTS.md").write_text("Prefer type: Recipe.", encoding="utf-8")
    client = FakeClient([  # Query must ground itself before it may answer
        msg(tool_calls=[tool_call("read_file", {"path": "wiki/AGENTS.md"})]),
        msg(content="ok"),
    ])
    make_ops(wiki, client).query("q", open_browser=False)
    system = client.calls[0]["messages"][0]
    assert system["role"] == "system"
    assert "Prefer type: Recipe." in system["content"]


def test_loop_stops_at_max_iterations(wiki):
    endless = [msg(tool_calls=[tool_call("list_dir", {"path": "wiki"})])] * (MAX_ITERATIONS + 10)
    client = FakeClient(endless)
    result = make_ops(wiki, client).lint()
    assert "iteration limit" in result
    # history must end on an assistant turn, not a tool result (Router persistence)
    assert client.calls[-1]["messages"][-1]["role"] == "assistant"


def _prims(store, tmp_path):
    return Primitives(store, tmp_path / "sources")


def test_ensure_index_entries_backfills_missing_page(tmp_path):
    store = LocalStore(tmp_path / "wiki")
    store.write("index.md", "# Index\n\n* [Alpha](/concepts/alpha.md) - a\n")
    store.write("concepts/alpha.md", "---\ntype: Concept\ntitle: Alpha\n---\nA\n")
    store.write("concepts/beta.md",
                "---\ntype: Concept\ntitle: Beta\ndescription: the beta\n---\nB\n")
    prims = _prims(store, tmp_path)
    added = ensure_index_entries(prims)
    assert added == ["concepts/beta.md"]
    index = store.read("index.md")
    assert "* [Beta](/concepts/beta.md) - the beta" in index
    assert "* [Alpha](/concepts/alpha.md) - a" in index  # existing entry untouched
    assert "Index: added missing catalog entries for concepts/beta.md" in store.read("log.md")
    # idempotent: a second run finds nothing to add
    assert ensure_index_entries(prims) == []


def test_ensure_index_entries_skips_reserved_and_agents(tmp_path):
    store = LocalStore(tmp_path / "wiki")
    store.write("index.md", "# Index\n")
    store.write("log.md", "history\n")
    store.write("AGENTS.md", "conventions\n")
    store.write("concepts/gamma.md", "---\ntype: Concept\ntitle: Gamma\n---\nG\n")
    added = ensure_index_entries(_prims(store, tmp_path))
    assert added == ["concepts/gamma.md"]  # log.md / AGENTS.md never cataloged


def test_refresh_index_badges_rewrites_only_the_named_entry(tmp_path):
    store = LocalStore(tmp_path / "wiki")
    store.write("index.md",
                "# Concepts\n\n"
                "* \U0001F7E2 [Alpha](/concepts/alpha.md) - a\n"
                "* [Beta](/concepts/beta.md) - b\n")
    store.write("concepts/alpha.md",
                "---\ntype: Concept\ntitle: Alpha\nstatus: drift_detected\n---\nA\n")
    store.write("concepts/beta.md", "---\ntype: Concept\ntitle: Beta\n---\nB\n")
    refreshed = refresh_index_badges(_prims(store, tmp_path), ["concepts/alpha.md"])
    assert refreshed == ["concepts/alpha.md"]
    index = store.read("index.md")
    assert "* \U0001F534 [Alpha](/concepts/alpha.md) - a" in index  # badge flipped
    assert "* [Beta](/concepts/beta.md) - b" in index  # untouched: no badge, same text


def test_refresh_index_badges_is_a_noop_for_an_unlisted_page(tmp_path):
    store = LocalStore(tmp_path / "wiki")
    store.write("index.md", "* [Alpha](/concepts/alpha.md) - a\n")
    store.write("concepts/alpha.md",
                "---\ntype: Concept\ntitle: Alpha\nstatus: active\n---\nA\n")
    assert refresh_index_badges(_prims(store, tmp_path), ["concepts/missing.md"]) == []
    assert store.read("index.md") == "* [Alpha](/concepts/alpha.md) - a\n"


def test_ingest_backfills_index_when_llm_forgets(wiki):
    # LLM writes a concept page but never updates index.md
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/concepts/alpha.md",
            "content": "---\ntype: Concept\ntitle: Alpha\n---\nalpha\n"})]),
        msg(content="Ingested."),
    ])
    report = make_ops(wiki, client).ingest("sources/a.txt")
    # on disk the href is relative to index.md, so it resolves when clicked in an
    # editor or a GitHub preview of the bundle (ADR 0021)...
    index = (wiki / "wiki" / "index.md").read_text(encoding="utf-8")
    assert "[Alpha](concepts/alpha.md)" in index
    # ...while every other layer still sees the OKF bundle-relative form
    assert "[Alpha](/concepts/alpha.md)" in LocalStore(wiki / "wiki").read("index.md")
    assert "concepts/alpha.md" in report  # report mentions the backfill


def test_lint_rejects_write_that_shrinks_a_page(wiki):
    store = LocalStore(wiki / "wiki")
    store.write("concepts/big.md",
                "---\ntype: Concept\ntitle: Big\n---\n" + "line\n" * 40)
    # LLM tries to overwrite the page with a stub, then gives up
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file", {
            "path": "wiki/concepts/big.md",
            "content": "---\ntype: Concept\n---\ngone\n"})]),
        msg(content="Left it alone."),
    ])
    make_ops(wiki, client).lint()
    # the destructive write was rejected — original content survives
    assert store.read("concepts/big.md").count("line") == 40
    tool_msg = [m for m in client.calls[-1]["messages"] if m["role"] == "tool"][0]
    assert "may not remove content" in tool_msg["content"]


def test_lint_allows_write_that_adds_a_link(wiki):
    store = LocalStore(wiki / "wiki")
    store.write("concepts/big.md",
                "---\ntype: Concept\ntitle: Big\n---\n" + "line\n" * 40)
    grown = ("---\ntype: Concept\ntitle: Big\n---\n" + "line\n" * 40
             + "\nSee also [Other](/concepts/other.md).\n")
    client = FakeClient([
        msg(tool_calls=[tool_call("write_file",
                                  {"path": "wiki/concepts/big.md", "content": grown})]),
        msg(content="Added a cross-link."),
    ])
    make_ops(wiki, client).lint()
    assert "[Other](/concepts/other.md)" in store.read("concepts/big.md")


class FakeUrlStore:
    """Stub store where every page has a live URL (xWiki-shaped) — render_answer_html
    must never render these locally, only rewrite links to the live URL."""

    def __init__(self, pages: dict[str, str]):
        self.pages = pages

    def walk(self):
        return sorted(self.pages)

    def read(self, rel):
        return self.pages[rel]

    def page_url(self, rel):
        return f"https://xwiki.example/bin/view/{rel[:-3]}"


def _linked_path(html_text: str) -> Path:
    """The filesystem path behind the first file:// href in rendered HTML."""
    from urllib.parse import urlparse
    from urllib.request import url2pathname
    href = html_text.split('href="')[1].split('"')[0]
    return Path(url2pathname(urlparse(href).path))


def test_render_answer_html_rewrites_local_link_to_rendered_page(tmp_path):
    store = LocalStore(tmp_path)
    store.write("concepts/beta.md", "---\ntype: Concept\n---\nBeta body.\n")
    out = render_answer_html("See [Beta](/concepts/beta.md).", store)
    html = out.read_text(encoding="utf-8")
    assert html.count('href="file://') == 1
    linked = _linked_path(html)
    assert linked.exists()
    assert "Beta body." in linked.read_text(encoding="utf-8")


def test_render_answer_html_keeps_an_anchor_on_the_rewritten_link(tmp_path):
    """ADR 0015's renderer is the third path over the same links (ADR 0021):
    an anchored citation must still point at the rendered page, anchor intact."""
    store = LocalStore(tmp_path)
    store.write("concepts/beta.md", "---\ntype: Concept\n---\n# Verification\nBeta body.\n")
    out = render_answer_html("See [Beta](/concepts/beta.md#Verification).", store)
    href = out.read_text(encoding="utf-8").split('href="')[1].split('"')[0]
    assert href.startswith("file://") and href.endswith("beta.html#Verification")


def test_render_answer_html_multi_hop_links_resolve(tmp_path):
    store = LocalStore(tmp_path)
    store.write("a.md", "---\ntype: Concept\n---\nSee [B](/b.md).\n")
    store.write("b.md", "---\ntype: Concept\n---\nSee [C](/c.md).\n")
    store.write("c.md", "---\ntype: Concept\n---\nEnd of the chain.\n")
    out = render_answer_html("Start at [A](/a.md).", store)
    a_html = _linked_path(out.read_text(encoding="utf-8"))
    b_html = _linked_path(a_html.read_text(encoding="utf-8"))
    c_html = _linked_path(b_html.read_text(encoding="utf-8"))
    assert "End of the chain." in c_html.read_text(encoding="utf-8")


def test_render_answer_html_delinks_a_not_yet_written_page(tmp_path):
    # This used to assert the href was kept verbatim, on the theory that an
    # unresolved bundle-relative link is "inert once rendered". It is not: the
    # answer opens as a file:// page, so href="/concepts/ghost.md" resolves
    # against the filesystem root and the browser tries to open a .md that is
    # not there — clickable, broken, indistinguishable from a working link until
    # clicked. Same reasoning ADR 0024 applied to the stored xWiki form.
    store = LocalStore(tmp_path)
    out = render_answer_html("See [Ghost](/concepts/ghost.md).", store)
    html = out.read_text(encoding="utf-8")
    assert "Ghost" in html          # the label stays readable
    assert "ghost.md" not in html   # but nothing clickable points nowhere
    assert "<a " not in html


def test_render_answer_html_uses_live_url_for_xwiki_backend(tmp_path):
    store = FakeUrlStore({"concepts/beta.md": "---\ntype: Concept\n---\nBeta body.\n"})
    out = render_answer_html("See [Beta](/concepts/beta.md).", store)
    html = out.read_text(encoding="utf-8")
    assert 'href="https://xwiki.example/bin/view/concepts/beta"' in html
    # no local rendering happens when every page has a live URL
    assert not any(out.parent.rglob("beta.html"))


# --- tool-loop robustness: a bad turn must cost the turn, not the session ---

def test_empty_final_message_is_not_accepted_as_an_answer(wiki):
    # The user-reported Query bug: the model reads, then ends its turn with no
    # text. That used to return "" as a finished answer, so the REPL offered to
    # save a document that had never been produced. It must be nudged instead.
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        msg(content=""),
        msg(content="Alpha relates to beta."),
    ])
    assert make_ops(wiki, client).query("how?", open_browser=False) == \
        "Alpha relates to beta."


def test_none_final_message_is_not_accepted_as_an_answer(wiki):
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        msg(content=None),
        msg(content="Alpha relates to beta."),
    ])
    assert make_ops(wiki, client).query("how?", open_browser=False) == \
        "Alpha relates to beta."


def test_persistently_empty_model_gives_up_without_burning_the_budget(wiki):
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        *[msg(content="") for _ in range(MAX_ITERATIONS)],
    ])
    answer = make_ops(wiki, client).query("how?", open_browser=False)
    assert answer.startswith("stopped:")
    # bounded by MAX_NUDGES, not MAX_ITERATIONS: an unanswering model must not
    # cost a full budget of paid API calls to say nothing
    assert len(client.calls) <= MAX_NUDGES + 2


def test_empty_answer_never_opens_a_browser(wiki, monkeypatch):
    opened = []
    monkeypatch.setattr("wikiagent.agent.webbrowser",
                        SimpleNamespace(open=lambda url: opened.append(url)))
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        *[msg(content="") for _ in range(MAX_ITERATIONS)],
    ])
    make_ops(wiki, client).query("how?")  # open_browser defaults to True
    assert opened == []


def test_zero_argument_tool_call_with_empty_arguments_string(wiki):
    # Several providers send "" rather than "{}" for a no-parameter tool. That
    # used to raise JSONDecodeError straight out of the loop and end the session.
    client = FakeClient([
        msg(tool_calls=[raw_tool_call("list_dir", "")]),
        msg(content="listed"),
    ])
    ops = make_ops(wiki, client)
    assert ops._loop("query", "u", ["list_dir"]) == "listed"


@pytest.mark.parametrize("arguments", ["", "null", "[1, 2]", "not json at all"])
def test_malformed_tool_arguments_come_back_as_an_error_result(wiki, arguments):
    client = FakeClient([
        msg(tool_calls=[raw_tool_call("read_file", arguments)]),
        msg(content="recovered"),
    ])
    ops = make_ops(wiki, client)
    assert ops._loop("query", "u", ["read_file"]) == "recovered"
    tool_results = [m["content"] for m in client.calls[-1]["messages"]
                    if m["role"] == "tool"]
    assert tool_results and tool_results[0].startswith("error:")


def test_a_raising_dispatch_becomes_an_error_result_not_a_crash(wiki):
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "sources/a.txt"})]),
        msg(content="recovered"),
    ])
    def boom(name, args):
        raise RuntimeError("provider exploded")
    ops = make_ops(wiki, client)
    assert ops._loop("query", "u", ["read_file"], dispatch=boom) == "recovered"
    tool_results = [m["content"] for m in client.calls[-1]["messages"]
                    if m["role"] == "tool"]
    assert "provider exploded" in tool_results[0]


def test_model_cannot_call_a_primitives_method_that_is_not_a_tool(wiki):
    # getattr on a model-supplied name reached every Primitives method,
    # including reset_writes — which would silently clear the write accumulator
    # mid-Operation and make the log entry under-report what was written.
    client = FakeClient([
        msg(tool_calls=[tool_call("reset_writes", {})]),
        msg(content="done"),
    ])
    ops = make_ops(wiki, client)
    ops.prims._writes = ["concepts/alpha.md"]
    ops._loop("query", "u", ["read_file"])
    assert ops.prims._writes == ["concepts/alpha.md"]


# --- one link form per backend, never a mix (user report) ---

def _hrefs(html: str) -> list[str]:
    import re as _re
    return _re.findall(r'href="([^"]+)"', html)


def test_local_backend_links_are_all_filesystem_html(tmp_path):
    store = LocalStore(tmp_path)
    store.write("svc/ledger.md", "---\ntype: Concept\n---\n\nThe ledger.\n")
    store.write("svc/other.md", "---\ntype: Concept\n---\n\nOther.\n")
    html = render_answer_html(
        "[A](/svc/ledger.md) and [B](/svc/other.md).", store
    ).read_text(encoding="utf-8")
    hrefs = _hrefs(html)
    assert len(hrefs) == 2
    assert all(h.startswith("file:///") and h.endswith(".html") for h in hrefs)


def test_xwiki_backend_links_are_all_wiki_urls(tmp_path):
    store = FakeUrlStore({"svc/ledger.md": "---\ntype: Concept\n---\n\nThe ledger.\n",
                          "svc/other.md": "---\ntype: Concept\n---\n\nOther.\n"})
    html = render_answer_html(
        "[A](/svc/ledger.md) and [B](/svc/other.md).", store
    ).read_text(encoding="utf-8")
    hrefs = _hrefs(html)
    assert len(hrefs) == 2
    assert all(h.startswith("https://xwiki.example/bin/view/") for h in hrefs)
    assert not any(h.endswith(".md") for h in hrefs)


def test_tool_path_prefixed_link_to_a_real_page_still_resolves(tmp_path):
    # A Query answer is rendered without ever going through write_file, so the
    # write-time tool-path fixup never saw it: `/wiki/svc/ledger.md` missed the
    # known-pages set and rendered as a dead file:///wiki/...md href.
    store = LocalStore(tmp_path)
    store.write("svc/ledger.md", "---\ntype: Concept\n---\n\nThe ledger.\n")
    html = render_answer_html("See [Ledger](/wiki/svc/ledger.md).",
                              store).read_text(encoding="utf-8")
    hrefs = _hrefs(html)
    assert hrefs and hrefs[0].endswith("svc/ledger.html")
    assert not any(h.endswith(".md") for h in hrefs)


def test_external_citation_link_ending_in_md_is_left_alone(tmp_path):
    # OKF asks for external sources under `# Citations`; one that happens to end
    # in .md must not be de-linked as though it were a missing wiki page.
    store = LocalStore(tmp_path)
    html = render_answer_html("See [the spec](https://example.com/okf/spec.md).",
                              store).read_text(encoding="utf-8")
    assert _hrefs(html) == ["https://example.com/okf/spec.md"]


def test_no_rendered_answer_link_ever_points_at_a_markdown_file(tmp_path):
    store = LocalStore(tmp_path)
    store.write("svc/ledger.md", "---\ntype: Concept\n---\n\nSee [G](/svc/gone.md).\n")
    answer = ("[Known](/svc/ledger.md) [Missing](/svc/gone.md) "
              "[Prefixed](/wiki/svc/ledger.md) [Anchored](/svc/ledger.md#Verification)")
    html = render_answer_html(answer, store).read_text(encoding="utf-8")
    internal = [h for h in _hrefs(html) if "://" not in h or h.startswith("file://")]
    assert internal and not any(h.split("#")[0].endswith(".md") for h in internal)


# --- small local models: reasoning blocks and sampling ---------------------

def test_a_reasoning_block_never_reaches_the_answer(wiki):
    """A local reasoning model's <think> lands in `content` whenever the server's
    chat template doesn't split it off. It is not the answer, and it must not be
    rendered to a human, relayed by the Router, or parsed as a record."""
    (wiki / "wiki" / "index.md").write_text("* [A](/c/a.md)\n", encoding="utf-8")
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "wiki/index.md"})]),
        msg(content="<think>The user wants X. Let me draft: maybe Y?</think>\n"
                    "The answer is Y."),
    ])
    answer = make_ops(wiki, client).query("what?", open_browser=False)
    assert answer == "The answer is Y."


def test_an_unterminated_reasoning_block_is_not_an_answer(wiki):
    """Cut off mid-thought (token ceiling): there is no answer in that message,
    so the loop must nudge rather than hand a half-thought to the user."""
    (wiki / "wiki" / "index.md").write_text("* [A](/c/a.md)\n", encoding="utf-8")
    client = FakeClient([
        msg(tool_calls=[tool_call("read_file", {"path": "wiki/index.md"})]),
        msg(content="<think>Let me start by considering"),
        msg(content="The answer is Y."),
    ])
    assert make_ops(wiki, client).query("what?", open_browser=False) == "The answer is Y."


def test_temperature_is_zero_unless_the_env_says_otherwise(wiki, monkeypatch):
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    client = FakeClient([msg(content="hi")])
    make_ops(wiki, client).lint()
    assert client.calls[0]["temperature"] == 0.0
    monkeypatch.setenv("LLM_TEMPERATURE", "0.3")
    client = FakeClient([msg(content="hi")])
    make_ops(wiki, client).lint()
    assert client.calls[0]["temperature"] == 0.3


def test_ingest_only_offers_fetch_url_for_a_url(wiki):
    """Every tool on the menu is a tool a weak model can pick wrongly."""
    def offered(source):
        client = FakeClient([
            msg(tool_calls=[tool_call("write_file", {
                "path": "wiki/c/a.md", "content": "---\ntype: Concept\n---\na\n"})]),
            msg(content="done"),
        ])
        make_ops(wiki, client).ingest(source)
        return {t["function"]["name"] for t in client.calls[0]["tools"]}

    assert "fetch_url" not in offered("sources/a.txt")
    assert "fetch_url" in offered("https://example.com/spec")


def test_the_model_is_told_when_the_budget_is_nearly_spent(wiki):
    """MAX_ITERATIONS is a ceiling the model cannot see, so it does not ration
    against it. Measured on a 9B: seven of fourteen verify_all pages died at the
    ceiling with findings in hand and no turn left to report them."""
    from wikiagent.agent import WRAP_UP_MARGIN
    # Explores forever, never writes: the shape that used to hit the ceiling.
    client = FakeClient([msg(tool_calls=[tool_call("read_file",
                                                   {"path": "sources/a.txt"}, id=f"c{i}")])
                         for i in range(MAX_ITERATIONS)])
    make_ops(wiki, client).ingest("sources/a.txt")
    nudged = [m for m in client.calls[-1]["messages"]
              if m.get("role") == "user" and "cut off" in (m.get("content") or "")]
    assert len(nudged) == 1, "exactly one wrap-up, not one per turn"
    assert "write_file" in nudged[0]["content"], "names the tool still owed"
    # It arrives with turns left to act on it, not on the very last one.
    sent_at = next(n for n, c in enumerate(client.calls)
                   if any("cut off" in (m.get("content") or "") for m in c["messages"]))
    assert MAX_ITERATIONS - sent_at >= WRAP_UP_MARGIN - 1
