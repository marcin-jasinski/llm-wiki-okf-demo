"""Single interactive entry point (ADR 0008): background watcher over the
Raw Sources Directory + foreground Router REPL, one process, `uv run main.py`.
"""

import sys
import threading
import time
from pathlib import Path

from wikiagent.config import build
from wikiagent.router import Router

POLL_INTERVAL = 3.0  # seconds
PROMPT = "\n> "
SAVE_PROMPT = "\nSave this answer to the wiki? [y/n]: "
APPLY_PROMPT = "\nApply these findings to the wiki page(s)? [y/n]: "
SUPERSEDE_PROMPT = "\nApply the proposed supersession(s) to the wiki page(s)? [y/n]: "

# Single-writer (the REPL thread), read by the watcher thread: whichever input()
# the REPL is currently blocked on, so a watcher report reprints the right one
# instead of always claiming the main "> " prompt is what's waiting for input.
_current_prompt = PROMPT


def new_files(sources_dir, seen: set) -> list[str]:
    """Relative paths of files under sources_dir not in `seen` (watcher poll)."""
    current = {p.relative_to(sources_dir).as_posix()
               for p in Path(sources_dir).rglob("*") if p.is_file()}
    return sorted(current - seen)


def report_ingest(router: Router, rel_path: str) -> None:
    """Print a watcher ingest report, then reprint the prompt.

    The watcher runs on a background thread while the foreground input() is
    blocked waiting on the user — printing the report alone leaves no visible
    prompt underneath it, so every report ends by redrawing one.
    """
    print(f"\n[watcher] new source detected: {rel_path} — ingesting…")
    # A failing ingest is one bad source, not the end of watching. Uncaught, it
    # unwinds out of the watcher thread, which then dies silently: every later
    # file dropped into the Raw Sources Directory is ignored for the rest of the
    # session with nothing on screen to say why.
    try:
        report = router.run_ingest(f"sources/{rel_path}")
    except Exception as e:
        report = f"error: ingest failed — {type(e).__name__}: {e}"
    router.note_watcher_ingest(rel_path, report)
    print(f"[watcher] {report}")
    print(_current_prompt, end="", flush=True)


def watch(router: Router, sources_dir, stop: threading.Event):
    try:
        seen = set(new_files(sources_dir, set()))  # pre-existing files are not re-ingested
    except OSError:
        seen = set()  # unreadable at startup; poll for it below rather than give up
    while not stop.wait(POLL_INTERVAL):
        try:
            fresh = new_files(sources_dir, seen)
        except OSError:
            continue  # directory momentarily gone/locked — try again next poll
        for f in fresh:
            seen.add(f)
            report_ingest(router, f)


def _ask(prompt: str) -> bool:
    """Ask a y/n question, keeping _current_prompt correct so a watcher report
    landing mid-question reprints the question, not the main prompt."""
    global _current_prompt
    _current_prompt = prompt
    try:
        return input(prompt.lstrip("\n")).strip().lower() in ("y", "yes")
    finally:
        _current_prompt = PROMPT


def maybe_prompt_save(router: Router) -> None:
    """After a query_wiki answer, ask y/n to file it (ADR 0014)."""
    if not router.awaiting_save:
        return
    if _ask(SAVE_PROMPT):
        print(router.file_last_answer())
    else:
        # "n" is an answer, not a deferral — the same rule the apply and
        # supersede prompts follow. It matters here because a bare Enter now
        # runs the prompt steps too, so a declined answer left armed would
        # re-offer itself on every empty line.
        router.awaiting_save = False


def maybe_prompt_apply(router: Router) -> None:
    """After a verification, ask y/n to write the findings onto the pages.

    The gate is here rather than in the Operation because Verify is read-only by
    construction (ADR 0018) — the model never writes, and this is the one place
    a human decides its findings become part of the wiki.
    """
    # Only ask about records that would actually land something: a failed or
    # finding-less verification is skipped by apply_pending_records anyway, so
    # prompting for it just asks the human to authorize a no-op.
    if not any(r.get("findings") and not r.get("error") for r in router.pending_records):
        # Nothing here can ever be applied — a failed parse, or a page with no
        # findings. Drop it rather than carrying it: the queue is long-lived now
        # (ADR 0027), and handle() no longer clears it at the top of each turn.
        router.pending_records = []
        return
    if _ask(APPLY_PROMPT):
        print(router.apply_pending_records())
    else:
        # "n" is an answer, not a deferral — same rule as a declined supersession.
        # The queue outlives the turn now that an ingest can fill it from the
        # watcher thread (ADR 0027), so without this a declined apply re-asks
        # after every later command forever.
        router.pending_records = []


def maybe_prompt_supersede(router: Router) -> None:
    """After an ingest proposes one, ask y/n to write it onto the wiki pages.

    Gated like a Verify apply (ADR 0022): Ingest only ever queues a
    supersession via record_supersession, never lands it itself — this is the
    one place a human decides an already-published page gets structurally
    edited.
    """
    if not router.pending_supersessions:
        return
    if _ask(SUPERSEDE_PROMPT):
        print(router.apply_pending_supersessions())
    else:
        # "n" is an answer, not a deferral. The queue survives across turns by
        # design (a watcher ingest can fill it outside handle()), so without
        # this a declined proposal re-asks on every single turn forever.
        router.pending_supersessions = []


def main():
    # Windows consoles default to a legacy code page (e.g. cp1250); LLM output
    # can carry characters outside it (✓, —, emoji). Print as UTF-8, replacing
    # the rare un-encodable glyph rather than crashing the REPL mid-demo.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    settings, client, prims, ops = build()
    router = Router(ops, prims, client, model=settings.model)
    stop = threading.Event()
    threading.Thread(target=watch, args=(router, settings.raw_sources_dir, stop),
                     daemon=True).start()
    print(f"llm-wiki-okf-demo — wiki: {settings.wiki_backend}, "
          f"llm: {settings.llm_backend}/{settings.model}")
    print("Talk to the wiki agent (Ctrl-C or 'exit' to quit).")
    try:
        while True:
            text = input(PROMPT).strip()
            if text.lower() in ("exit", "quit"):
                break
            # An empty line still runs the y/n steps below rather than skipping
            # straight back to the prompt. A background ingest can queue findings
            # or a supersession while nobody is typing (ADR 0027), and pressing
            # enter is what a human coming back to the REPL actually does — the
            # queue was pointless if it only surfaced after a typed command.
            if text:
                # The trust boundary for the session: a failed turn (network blip,
                # provider error, a bug in one Operation) must cost that turn, not
                # the REPL and the conversation history with it.
                try:
                    print(router.handle(text))
                except Exception as e:
                    print(f"error: {type(e).__name__}: {e}")
                    continue
            for prompt_step in (maybe_prompt_save, maybe_prompt_apply,
                                maybe_prompt_supersede):
                # Same boundary as handle(): a write that fails mid-apply costs
                # that apply, not the session. EOFError/KeyboardInterrupt from
                # input() are deliberately not caught here — they mean quit.
                try:
                    prompt_step(router)
                except Exception as e:
                    print(f"error: {type(e).__name__}: {e}")
    except (KeyboardInterrupt, EOFError):
        pass
    stop.set()


if __name__ == "__main__":
    main()
