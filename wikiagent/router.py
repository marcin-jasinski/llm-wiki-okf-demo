"""The Router: the top-level tool-calling loop behind the REPL (ADR 0008).

Its LLM-facing tools are the four Operations. Filing a Query answer into the
wiki stays human-gated but is now a deterministic REPL-level y/n prompt, not
an LLM-decided tool call (ADR 0006, amended by ADR 0014).
"""

import re
import threading

from wikiagent import okf
from wikiagent.agent import tool_spec, STR, run_tool_loop, ensure_index_entries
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

    def handle(self, text: str) -> str:
        self.awaiting_save = False
        self.pending_records = []
        while self.watcher_notes:
            self.messages.append({"role": "system", "content": self.watcher_notes.pop(0)})
        self.messages.append({"role": "user", "content": text})
        return run_tool_loop(self.client, self.model, self.messages,
                             ROUTER_TOOLS, self._dispatch)

    def run_ingest(self, source: str) -> str:
        """Ingest under the shared lock — used by both the Router and the watcher."""
        with self.lock:
            return self.ops.ingest(source)

    def file_last_answer(self) -> str:
        """Deterministically file the last query answer (ADR 0006, amended by ADR 0014).

        Triggered by the REPL's y/n prompt, never by the LLM — the write is a
        plain wrap-with-frontmatter, not a second judgment call.
        """
        if not self.last_answer:
            return "error: no query answer to file — run a query first"
        path = f"wiki/query-answers/{_slugify(self.last_question or 'answer')}.md"
        page = wrap_frontmatter(self.last_answer, type="Query Answer",
                                title=(self.last_question or "Query answer").strip())
        try:
            self.prims.write_file(path, page)
        except SandboxError as e:
            return f"error: {e}"
        ensure_index_entries(self.prims.store)  # keep the filed answer out of orphan-hood
        self.awaiting_save = False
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
                                           commit=record["commit"]))
                except (SandboxError, FileNotFoundError, OSError) as e:
                    skipped.append(f"{rel} ({e})")
                    continue
                # Same line the REPL just showed: log.md keeps the run-by-run
                # history (ADR 0019), and a status with no tally behind it makes
                # the history unreadable without reopening every page.
                self.prims.append_log(f"Verification: {summarize(record)}")
                applied.append(rel)
        self.pending_records = []
        msg = f"applied verification to {len(applied)} page(s): {', '.join(applied)}" \
            if applied else "applied nothing"
        return msg + (f"; skipped {', '.join(skipped)}" if skipped else "")

    def _dispatch(self, name: str, args: dict) -> str:
        if name == "ingest_source":
            return self.run_ingest(args["source"])
        if name == "query_wiki":
            with self.lock:
                answer = self.ops.query(args["question"])
                self.last_answer = answer
                self.last_question = args["question"]
                self.awaiting_save = True
            return answer
        if name == "lint_wiki":
            with self.lock:
                return self.ops.lint()
        if name in ("verify_page", "verify_wiki"):
            with self.lock:
                records = ([self.ops.verify(args["page"])] if name == "verify_page"
                           else self.ops.verify_all())
            # Accumulate rather than overwrite: a turn can call verify_page more
            # than once (one page at a time), and each call's findings must
            # still be there for the apply step, not just the last one's.
            self.pending_records += records
            lines = [summarize(r) for r in records]
            summaries = [r.get("summary") for r in records if r.get("summary")]
            return "\n".join(lines + summaries)
        return f"error: unknown tool {name}"
