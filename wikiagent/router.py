"""The Router: the top-level tool-calling loop behind the REPL (ADR 0008).

Its LLM-facing tools are the four Operations. Filing a Query answer into the
wiki stays human-gated but is now a deterministic REPL-level y/n prompt, not
an LLM-decided tool call (ADR 0006, amended by ADR 0014).
"""

import re
import threading

from wikiagent import okf
from wikiagent.agent import (tool_spec, STR, run_tool_loop, ensure_index_entries,
                             is_answer, refresh_index_badges, refresh_stored_links)
from wikiagent.okf import wrap_frontmatter
from wikiagent.primitives import SandboxError

ROUTER_PROMPT = """\
You are the router for a wiki-maintaining agent. Interpret the user's request and call the
right tool; you never read or write wiki files yourself:
- ingest_source: integrate a new source into the wiki. Sources are files under sources/
  (e.g. "sources/notes.md") or URLs.
- query_wiki: answer a question from the wiki (read-only).
- lint_wiki: self-heal structural wiki issues.
- verify_page: check one wiki page's claims against the code in code/ (read-only).
- verify_wiki: the same check across every page.
Relay each tool's result back to the user concisely. If the request matches no tool, just
answer conversationally and mention what you can do.
You may also see `[background]` system notes reporting a source the file watcher already
ingested on its own. Use those to answer status questions ("are you still ingesting X?",
"did that finish?") — never call ingest_source again for a source already reported that way
unless the user names a new file or explicitly asks you to redo it."""

ROUTER_TOOLS = [
    tool_spec("ingest_source", "Integrate a sources/ file or URL into the wiki.",
              {"source": STR}, ["source"]),
    tool_spec("query_wiki", "Answer a question from the wiki (read-only).",
              {"question": STR}, ["question"]),
    tool_spec("lint_wiki", "Self-heal structural wiki issues.", {}, []),
    tool_spec("verify_page", "Check one wiki page's claims against the code root "
              "(read-only). Pass its path, e.g. 'services/payments.md'.",
              {"page": STR}, ["page"]),
    tool_spec("verify_wiki", "Check every wiki page's claims against the code root "
              "(read-only).", {}, []),
]


def summarize(record: dict) -> str:
    """One human-readable line per verification, for the REPL."""
    if record.get("error"):
        return f"{record.get('page', '?')}: verification failed — {record['error']}"
    findings = record.get("findings", [])
    counts = {o: sum(1 for f in findings if f.get("outcome") == o) for o in okf.OUTCOMES}
    tally = ", ".join(f"{n} {o}" for o, n in counts.items() if n)
    return (f"{record['page']}: {okf.page_status(findings)} "
            f"({tally or 'no findings'}) against {record['commit']}")


# Turns of running conversation kept after the system prompt (see _trim_history).
MAX_HISTORY = 40


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60] or "answer"


class Router:
    def __init__(self, ops, prims, client, model: str):
        self.ops = ops
        self.prims = prims
        self.client = client
        self.model = model
        self.lock = threading.Lock()  # serializes Operations with the watcher (ADR 0008)
        self.last_answer = None
        self.last_question = None
        self.awaiting_save = False  # a fresh query_wiki answer is offerable to file (ADR 0014)
        # verifications awaiting the apply y/n (ADR 0018)
        self.pending_records: list[dict] = []
        # supersessions Ingest proposed, awaiting the apply y/n (ADR 0022).
        # Unlike pending_records, NOT reset at the top of every handle() turn:
        # ingest_source can also run from the watcher thread, outside handle()
        # entirely, and a start-of-turn reset would silently drop a background
        # ingest's proposal before the human ever saw a prompt for it. It only
        # ever clears when actually applied.
        self.pending_supersessions: list[dict] = []
        self.messages = [{"role": "system", "content": ROUTER_PROMPT}]
        # Background ingests the watcher thread reported since the last turn,
        # queued here rather than appended straight to self.messages: messages
        # is only ever mutated from the REPL thread this way, so a watcher
        # ingest landing mid-turn can't interleave with an in-flight tool loop.
        self.watcher_notes: list[str] = []

    def note_watcher_ingest(self, rel_path: str, report: str) -> None:
        """Record a watcher-triggered ingest so the router can answer questions
        about it. Without this, the router has no memory of ingests the watcher
        ran directly (it calls run_ingest, bypassing handle()/messages entirely),
        so a status question like "are you still ingesting docs?" had nothing to
        go on and got misread as a fresh ingest_source("docs") command."""
        self.watcher_notes.append(
            f"[background] the file watcher ingested sources/{rel_path} automatically. "
            f"Result: {report}"
        )

    def _trim_history(self) -> None:
        """Cap the running conversation at MAX_HISTORY turns after the system
        prompt. It holds every tool result verbatim — whole ingest reports,
        whole query answers, whole verification records — and the entire list is
        re-sent on every turn, so an unbounded history makes a long REPL session
        cost quadratically more tokens and eventually exceed the context window.

        The cut point is advanced past any leading `tool` message: a tool result
        whose assistant tool_calls turn was dropped is an invalid conversation
        and the API rejects the whole request.
        """
        if len(self.messages) <= MAX_HISTORY + 1:
            return
        cut = len(self.messages) - MAX_HISTORY
        while cut < len(self.messages) and self.messages[cut].get("role") == "tool":
            cut += 1
        del self.messages[1:cut]

    def handle(self, text: str) -> str:
        self.awaiting_save = False
        self.pending_records = []
        self._trim_history()
        while self.watcher_notes:
            self.messages.append({"role": "system", "content": self.watcher_notes.pop(0)})
        self.messages.append({"role": "user", "content": text})
        return run_tool_loop(self.client, self.model, self.messages,
                             ROUTER_TOOLS, self._dispatch)

    def run_ingest(self, source: str) -> str:
        """Ingest under the shared lock — used by both the Router and the watcher."""
        with self.lock:
            report = self.ops.ingest(source)
            # Hand off this run's proposals to the Router (ADR 0022), the same
            # queued-for-confirmation shape verify_page/verify_wiki already use.
            self.pending_supersessions += self.ops.pending_supersessions
            return report

    def file_last_answer(self) -> str:
        """Deterministically file the last query answer (ADR 0006, amended by ADR 0014).

        Triggered by the REPL's y/n prompt, never by the LLM — the write is a
        plain wrap-with-frontmatter, not a second judgment call.
        """
        if not is_answer(self.last_answer):
            return "error: no query answer to file — run a query first"
        path = f"wiki/query-answers/{_slugify(self.last_question or 'answer')}.md"
        page = wrap_frontmatter(self.last_answer, type="Query Answer",
                                title=(self.last_question or "Query answer").strip())
        # Under the lock like every other write flow: this one runs from the
        # REPL's y/n prompt, so without it a watcher-thread ingest can interleave
        # its own writes and share the single `prims` write accumulator.
        with self.lock:
            self.prims.reset_writes()  # ticket 14: clear any pollution from an earlier,
            # unrelated flow before ensure_index_entries's own append_log call below.
            try:
                self.prims.write_file(path, page)
            except (SandboxError, OSError) as e:
                return f"error: {e}"
            ensure_index_entries(self.prims)  # keep the filed answer out of orphan-hood
            refresh_stored_links(self.prims.store)  # the answer's citations are targets now
            self.awaiting_save = False
            # This flow files no log entry of its own — don't leave the filed page's
            # write sitting in the accumulator for some later, unrelated append_log
            # call to misreport as its own (ticket 14).
            self.prims.reset_writes()
        return f"filed the answer at {path}"

    def apply_pending_records(self) -> str:
        """Write the pending verification records onto their pages (ADR 0018).

        Deterministic and human-gated, exactly like file_last_answer: the model
        decided what the findings ARE, but not a single byte of how they land on
        the page. Records that failed to parse are skipped, not guessed at.
        """
        if not self.pending_records:
            return "error: nothing to apply — run a verification first"
        applied, skipped = [], []
        self.prims.reset_writes()  # ticket 14: fresh per apply, not per record —
        # each record's own append_log call below still only sees that record's
        # writes, because append_log consumes (clears) the accumulator it reads.
        with self.lock:
            for record in self.pending_records:
                if record.get("error") or not record.get("findings"):
                    skipped.append(record.get("page", "?"))
                    continue
                rel = record["page"]
                try:
                    page = self.prims.store.read(rel)
                    self.prims.write_file(
                        f"wiki/{rel}",
                        okf.apply_findings(page, record["findings"],
                                           commit=record["commit"],
                                           code_dir=self.prims.code_dir))
                except (SandboxError, FileNotFoundError, OSError) as e:
                    skipped.append(f"{rel} ({e})")
                    continue
                # A re-verify can flip active <-> drift_detected: keep the
                # catalog badge honest, not just the page itself (ADR 0023 part B).
                refresh_index_badges(self.prims, [rel])
                # Same line the REPL just showed: log.md keeps the run-by-run
                # history (ADR 0019), and a status with no tally behind it makes
                # the history unreadable without reopening every page.
                self.prims.append_log(f"Verification: {summarize(record)}")
                applied.append(rel)
        self.pending_records = []
        msg = f"applied verification to {len(applied)} page(s): {', '.join(applied)}" \
            if applied else "applied nothing"
        return msg + (f"; skipped {', '.join(skipped)}" if skipped else "")

    def apply_pending_supersessions(self) -> str:
        """Write the pending supersession records onto their pages (ADR 0022).

        Deterministic and human-gated, exactly like apply_pending_records: the
        model decided WHICH page/section is superseded by WHICH new page, but
        not a single byte of how that lands — `okf.apply_supersession` and
        `okf.mark_supersedes` do the actual edit. Unlike a re-verify, this
        never touches `status` or the catalog badge — orthogonal fact (ADR 0022).
        """
        if not self.pending_supersessions:
            return "error: nothing to apply — no supersession was proposed"
        applied, skipped = [], []
        self.prims.reset_writes()  # ticket 14: fresh per apply, not per record —
        # each record's own append_log call below still only sees that record's
        # writes, because append_log consumes (clears) the accumulator it reads.
        with self.lock:
            for sup in self.pending_supersessions:
                old_rel = str(sup.get("old_page", "")).replace("\\", "/").strip("/") \
                    .removeprefix("wiki/")
                new_rel = str(sup.get("new_page", "")).replace("\\", "/").strip("/") \
                    .removeprefix("wiki/")
                section = str(sup.get("section", ""))
                try:
                    old_text = self.prims.store.read(old_rel)
                    new_text = self.prims.store.read(new_rel)
                    self.prims.write_file(
                        f"wiki/{old_rel}",
                        okf.apply_supersession(old_text, section, new_page=new_rel))
                    self.prims.write_file(
                        f"wiki/{new_rel}",
                        okf.mark_supersedes(new_text, old_page=old_rel))
                except (SandboxError, FileNotFoundError, OSError) as e:
                    skipped.append(f"{old_rel} ({e})")
                    continue
                self.prims.append_log(
                    f"Supersession: {old_rel} section {section!r} superseded by {new_rel}")
                applied.append(old_rel)
        self.pending_supersessions = []
        msg = f"applied supersession to {len(applied)} page(s): {', '.join(applied)}" \
            if applied else "applied nothing"
        return msg + (f"; skipped {', '.join(skipped)}" if skipped else "")

    def _dispatch(self, name: str, args: dict) -> str:
        # `.get`, never `args[...]`: the arguments are model output. A tool call
        # that omits a required key used to raise KeyError straight out of the
        # tool loop and end the REPL session, instead of telling the model what
        # it left out so it can call again.
        def need(key: str) -> str:
            return str(args.get(key) or "").strip()

        if name == "ingest_source":
            source = need("source")
            if not source:
                return "error: ingest_source needs a `source` — a sources/ path or a URL"
            return self.run_ingest(source)
        if name == "query_wiki":
            question = need("question")
            if not question:
                return "error: query_wiki needs a `question`"
            with self.lock:
                answer = self.ops.query(question)
                # Only a real answer is offerable to file (ADR 0014). An empty
                # or "stopped:" result used to arm the save prompt anyway, so
                # the REPL asked whether to save a document that was never
                # produced — and answering yes filed nothing.
                if not is_answer(answer):
                    return answer or "error: the query produced no answer"
                self.last_answer = answer
                self.last_question = question
                self.awaiting_save = True
            return answer
        if name == "lint_wiki":
            with self.lock:
                return self.ops.lint()
        if name in ("verify_page", "verify_wiki"):
            if name == "verify_page" and not need("page"):
                return ("error: verify_page needs a `page` — a bundle-relative path "
                        "like 'services/payments.md'")
            with self.lock:
                records = ([self.ops.verify(need("page"))] if name == "verify_page"
                           else self.ops.verify_all())
            # Accumulate rather than overwrite: a turn can call verify_page more
            # than once (one page at a time), and each call's findings must
            # still be there for the apply step, not just the last one's.
            self.pending_records += records
            lines = [summarize(r) for r in records]
            summaries = [r.get("summary") for r in records if r.get("summary")]
            return "\n".join(lines + summaries)
        return f"error: unknown tool {name}"
