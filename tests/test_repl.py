"""REPL seam: the watcher must always leave a visible prompt behind (grilling
session, .scratch/repl-ux-fixes), and the y/n auto-file flow after a query.
"""

from types import SimpleNamespace

import wikiagent.repl as repl
from wikiagent.repl import (
    PROMPT,
    SAVE_PROMPT,
    maybe_prompt_apply,
    maybe_prompt_save,
    maybe_prompt_supersede,
    new_files,
    report_ingest,
)


def test_watcher_picks_up_docx(tmp_path):
    # the watcher globs every file, not a markdown allow-list — a legacy .docx
    # dropped in must trigger an ingest like any other source (ADR 0020)
    (tmp_path / "design.docx").write_bytes(b"PK\x03\x04")
    assert new_files(tmp_path, set()) == ["design.docx"]


def test_report_ingest_reprints_prompt(capsys):
    router = SimpleNamespace(run_ingest=lambda source: "ingested",
                             note_watcher_ingest=lambda rel_path, report: None)
    report_ingest(router, "notes.txt")
    out = capsys.readouterr().out
    assert out.endswith(PROMPT)


def test_report_ingest_reprints_whichever_prompt_is_currently_active(monkeypatch, capsys):
    # e.g. the watcher fires while the y/n save prompt (not the main "> ") is
    # the one actually blocked on input() — the reprint must match, not lie.
    monkeypatch.setattr(repl, "_current_prompt", SAVE_PROMPT)
    router = SimpleNamespace(run_ingest=lambda source: "ingested",
                             note_watcher_ingest=lambda rel_path, report: None)
    report_ingest(router, "notes.txt")
    assert capsys.readouterr().out.endswith(SAVE_PROMPT)


def test_report_ingest_runs_under_sources_prefix(capsys):
    calls = []
    router = SimpleNamespace(run_ingest=lambda source: calls.append(source) or "ok",
                             note_watcher_ingest=lambda rel_path, report: None)
    report_ingest(router, "notes.txt")
    assert calls == ["sources/notes.txt"]


def test_maybe_prompt_save_skips_when_not_awaiting(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: (_ for _ in ()).throw(
        AssertionError("input() should not be called")))
    maybe_prompt_save(SimpleNamespace(awaiting_save=False))


def test_maybe_prompt_save_files_on_yes(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    router = SimpleNamespace(awaiting_save=True, file_last_answer=lambda: "filed at x")
    maybe_prompt_save(router)
    assert "filed at x" in capsys.readouterr().out


def test_maybe_prompt_save_skips_on_no(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    calls = []
    router = SimpleNamespace(awaiting_save=True, file_last_answer=lambda: calls.append(1))
    maybe_prompt_save(router)
    assert calls == []


def test_maybe_prompt_save_forgets_a_declined_answer(monkeypatch):
    # A bare Enter runs the y/n steps too (so a background ingest's findings
    # surface when a human comes back), which means an offer left armed after
    # "n" would re-ask itself on every empty line.
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    router = SimpleNamespace(awaiting_save=True, file_last_answer=lambda: "unused")
    maybe_prompt_save(router)
    assert router.awaiting_save is False
    maybe_prompt_save(router)  # second turn: no input() left to consume


def test_maybe_prompt_save_accepts_yes_case_insensitive(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "YES")
    router = SimpleNamespace(awaiting_save=True, file_last_answer=lambda: "filed at x")
    maybe_prompt_save(router)
    assert "filed at x" in capsys.readouterr().out


def test_maybe_prompt_save_marks_save_prompt_active_while_blocked(monkeypatch):
    seen_while_blocked = []

    def fake_input(prompt):
        seen_while_blocked.append(repl._current_prompt)
        return "n"

    monkeypatch.setattr("builtins.input", fake_input)
    router = SimpleNamespace(awaiting_save=True, file_last_answer=lambda: "unused")
    maybe_prompt_save(router)
    assert seen_while_blocked == [SAVE_PROMPT]
    assert repl._current_prompt == PROMPT  # restored once the answer comes back


def test_maybe_prompt_supersede_skips_when_nothing_pending(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: (_ for _ in ()).throw(
        AssertionError("input() should not be called")))
    maybe_prompt_supersede(SimpleNamespace(pending_supersessions=[]))


def test_maybe_prompt_supersede_applies_on_yes(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    router = SimpleNamespace(pending_supersessions=[{"old_page": "x.md"}],
                             apply_pending_supersessions=lambda: "applied supersession to 1 page(s): x.md")
    maybe_prompt_supersede(router)
    assert "applied supersession" in capsys.readouterr().out


def test_maybe_prompt_supersede_skips_on_no(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    calls = []
    router = SimpleNamespace(pending_supersessions=[{"old_page": "x.md"}],
                             apply_pending_supersessions=lambda: calls.append(1))
    maybe_prompt_supersede(router)
    assert calls == []


def test_maybe_prompt_supersede_forgets_declined_proposal(monkeypatch):
    # "n" must not leave the proposal queued: the queue outlives the turn, so a
    # kept-on-decline proposal re-prompts after every later command forever.
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    router = SimpleNamespace(pending_supersessions=[{"old_page": "x.md"}],
                             apply_pending_supersessions=lambda: "unused")
    maybe_prompt_supersede(router)
    assert router.pending_supersessions == []
    maybe_prompt_supersede(router)  # second turn: no input() left to consume


def test_maybe_prompt_apply_skips_when_verification_produced_nothing(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: (_ for _ in ()).throw(
        AssertionError("input() should not be called")))
    maybe_prompt_apply(SimpleNamespace(pending_records=[
        {"page": "a.md", "error": "Verify's JSON record could not be parsed"},
        {"page": "b.md", "findings": []},
    ]))


def test_maybe_prompt_apply_asks_when_a_record_has_findings(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    router = SimpleNamespace(
        pending_records=[{"page": "a.md", "error": "boom"},
                         {"page": "b.md", "findings": [{"outcome": "confirmed"}]}],
        apply_pending_records=lambda: "applied verification to 1 page(s): b.md")
    maybe_prompt_apply(router)
    assert "applied verification" in capsys.readouterr().out


def test_report_ingest_survives_a_failing_ingest(capsys):
    # Uncaught, the exception unwinds out of the watcher THREAD, which dies
    # silently: every later file dropped into the Raw Sources Directory is
    # ignored for the rest of the session, with nothing on screen to say why.
    noted = []
    router = SimpleNamespace(
        run_ingest=lambda source: (_ for _ in ()).throw(RuntimeError("boom")),
        note_watcher_ingest=lambda rel_path, report: noted.append(report))
    report_ingest(router, "broken.docx")
    out = capsys.readouterr().out
    assert "boom" in out and out.endswith(PROMPT)
    assert noted and "boom" in noted[0]  # the router can still answer about it


def test_watcher_thread_keeps_polling_after_a_failure(tmp_path):
    import threading
    router = SimpleNamespace(
        run_ingest=lambda source: (_ for _ in ()).throw(RuntimeError("boom")),
        note_watcher_ingest=lambda rel_path, report: None)
    stop = threading.Event()
    t = threading.Thread(target=repl.watch, args=(router, tmp_path, stop), daemon=True)
    t.start()
    (tmp_path / "new.md").write_text("x", encoding="utf-8")
    t.join(timeout=repl.POLL_INTERVAL * 3)
    alive = t.is_alive()
    stop.set()
    assert alive, "watcher thread died on a failing ingest"


def test_watch_survives_a_missing_sources_directory(tmp_path):
    import threading
    stop = threading.Event()
    missing = tmp_path / "not-created-yet"
    router = SimpleNamespace(run_ingest=lambda source: "ok",
                             note_watcher_ingest=lambda rel_path, report: None)
    t = threading.Thread(target=repl.watch, args=(router, missing, stop), daemon=True)
    t.start()
    t.join(timeout=repl.POLL_INTERVAL * 2)
    alive = t.is_alive()
    stop.set()
    assert alive


def test_maybe_prompt_save_does_not_ask_when_the_query_produced_nothing(monkeypatch):
    # The user-reported symptom, at the REPL seam: no answer means no offer.
    monkeypatch.setattr("builtins.input", lambda prompt: (_ for _ in ()).throw(
        AssertionError("input() should not be called")))
    maybe_prompt_save(SimpleNamespace(awaiting_save=False, last_answer=""))
