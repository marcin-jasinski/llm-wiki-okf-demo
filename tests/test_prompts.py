"""The Domain Pack seam (ADR 0025): prompts are files, and a pack overrides
them one file at a time.

What is under test is the lookup rule, not the prose — a pack supplies a file
or it does not, and anything it does not supply (or names wrong) must fall back
to the built-in rather than raise, because a typo in a pack filename should cost
that one prompt and not the REPL.
"""

import pytest

from wikiagent.agent import PROMPT_DIR, load_prompt, tools_for

PROMPT_NAMES = ("conventions", "ingest", "query", "lint", "verify", "router", "evidence")


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """An empty Domain Pack, active for the duration of the test."""
    d = tmp_path / "pack"
    d.mkdir()
    monkeypatch.setenv("DOMAIN_DIR", str(d))
    return d


def test_every_prompt_the_agent_asks_for_ships_built_in(monkeypatch):
    monkeypatch.delenv("DOMAIN_DIR", raising=False)
    for name in PROMPT_NAMES:
        assert load_prompt(name).strip()
        assert (PROMPT_DIR / f"{name}.md").exists()


def test_pack_file_wins_over_the_built_in(pack):
    (pack / "ingest.md").write_text("Operation: Ingest. Do it the policy way.",
                                    encoding="utf-8")
    assert load_prompt("ingest") == "Operation: Ingest. Do it the policy way."


def test_pack_overrides_are_per_file_not_wholesale(pack):
    """The point of the fallback: a pack may be one file (ADR 0025)."""
    (pack / "verify.md").write_text("Operation: Verify. Policy rules.", encoding="utf-8")
    assert load_prompt("verify") == "Operation: Verify. Policy rules."
    assert load_prompt("ingest") == (PROMPT_DIR / "ingest.md").read_text(
        encoding="utf-8").strip()


def test_unreadable_override_falls_back_rather_than_raising(pack):
    # A directory where a file was expected is the shape a misnamed/half-made
    # pack entry takes on disk; read_text raises OSError on it.
    (pack / "lint.md").mkdir()
    assert load_prompt("lint") == (PROMPT_DIR / "lint.md").read_text(
        encoding="utf-8").strip()


def test_missing_domain_dir_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("DOMAIN_DIR", str(tmp_path / "no-such-pack"))
    assert load_prompt("query") == (PROMPT_DIR / "query.md").read_text(
        encoding="utf-8").strip()


def test_conventions_no_longer_names_example_page_kinds(monkeypatch):
    """AGENTS.md carries the taxonomy; the built-in prompt naming a competing
    set of directories was a live disagreement between the two (ADR 0025)."""
    monkeypatch.delenv("DOMAIN_DIR", raising=False)
    conventions = load_prompt("conventions")
    for kind in ("`runbooks/`", "`incidents/`"):
        assert kind not in conventions


def _description(specs, name):
    return next(s["function"]["description"] for s in specs
                if s["function"]["name"] == name)


def test_evidence_slot_reaches_all_three_tool_descriptions(pack):
    (pack / "evidence.md").write_text("the signed policy documents", encoding="utf-8")
    specs = tools_for(["read_file", "list_dir", "grep", "write_file"])
    for tool in ("read_file", "list_dir", "grep"):
        assert "the signed policy documents" in _description(specs, tool)
    # Every other description is protocol text and stays exactly as coded.
    assert "{evidence}" not in _description(specs, "write_file")


def test_the_shipped_policy_pack_actually_resolves(monkeypatch):
    """A pack file with a misspelt name falls back silently — which is the right
    behaviour and a bad way to find out. This pins the shipped pack: the two
    files it means to override are the two that win."""
    monkeypatch.setenv("DOMAIN_DIR", str(PROMPT_DIR.parents[1] / "domains" / "policy"))
    assert "Procedures Register" in load_prompt("evidence")
    assert "HR-R-000" in load_prompt("verify")
    # and the rest still comes from the built-ins, which is the point of the pack
    for name in ("conventions", "ingest", "query", "lint", "router"):
        assert load_prompt(name) == (PROMPT_DIR / f"{name}.md").read_text(
            encoding="utf-8").strip()


def test_tool_specs_stay_a_constant_whitelist(pack):
    """`_dispatch` gates on `name not in TOOL_SPECS` — a security boundary that
    must not start depending on a file read."""
    from wikiagent.agent import TOOL_SPECS
    assert "{evidence}" in TOOL_SPECS["read_file"]["function"]["description"]
    assert set(TOOL_SPECS) >= {"read_file", "write_file", "grep"}
