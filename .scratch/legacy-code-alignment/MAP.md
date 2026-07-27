# Map: Legacy Architecture Onboarding & Code Alignment — the drift demo

Labels: wayfinder:map
Status: closed 2026-07-27 — tickets 01–07 resolved, 08 ruled out of scope (superseded).
Continues as the [Presentable Legacy Demo map](../presentable-legacy-demo/MAP.md).
Children: issues/01 … issues/08

## Destination

A **second flagship demo**, shipped and live-verified, showing LLM Wiki + OKF doing
what naive chunk retrieval cannot: legacy 2019 `.docx` design docs for **Payments &
Invoicing** (carrying SVN-style provenance) are ingested; a new fourth Operation,
**Verify**, checks them against a real buildable Spring/Maven tree in-repo; the drift
is caught (legacy doc says synchronous `REST /api/v1/invoices`, the code emits
`InvoiceRequestedEvent` over Kafka); the drift is written into the wiki as OKF
metadata + `[DEPRECATED]` markers + callouts; pages are published to xWiki; Q&A returns
audit-ready answers pointing at both the superseded source doc and the code that
supersedes it. Plus one **re-verify beat**: edit the Java code, re-run Verify, watch a
page flip back to `drift_detected` against a new commit.

Done = `docs/demo-legacy.md`, a scripted walkthrough with **real captured output from an
end-to-end run against the running xWiki**, plus tests covering the new Verify path and
`.docx` ingest.

## Notes

- **Execution is in scope for this map.** Task tickets build; they do not merely decide.
- Follow-up effort after the `okf-demo` map (closed 2026-07-11) and `repl-ux-fixes`
  (closed 2026-07-13). The agent, both storage backends, and ADRs 0001–0017 already exist
  and work — this map extends them, it does not rebuild them.
- Specs in-repo: `docs/concepts/okf_spec.md` (OKF v0.1), `docs/concepts/llm-wiki.md`.
  Vocabulary: `CONTEXT.md`. Decisions: `docs/adr/0001–0017`.
- New architecture-shaping decisions become ADRs (next free number: 0018). Use
  /domain-modeling; add new vocabulary to `CONTEXT.md`.
- Skills per ticket type: /research, /grilling, /domain-modeling, /prototype, /tdd on build tickets.
- **Charting decisions (pre-ticket, from the grilling session):**
  - *No vector-RAG baseline arm is built.* The contrast is made in prose in the
    walkthrough; the proof burden sits entirely on the OKF arm being visibly audit-ready.
  - Meridian (`demo/sources.baseline/`, `docs/demo.md`) **stays** — this is a second
    scenario, not a replacement.
  - Codebase is **synthetic, in-repo, and buildable** (Maven + pom.xml, compiles). The
    agent still only reads source; the build exists for credibility. Adds a JDK/Maven
    prerequisite to the demo.
  - Legacy docs are **real `.docx`**, parsed with `python-docx` (pure Python, no system
    deps). Not `.doc` binary, not markdown stand-ins.
  - Code-vs-doc verification is a **fourth Operation, Verify** — not folded into Ingest,
    and not an extension of Lint (ADR 0007's structural-only rule stands).
  - **No SVN server.** Provenance is metadata only: repo path, r-number, author, 2019 date,
    carried in the legacy docs and recorded in OKF frontmatter.
  - Headline path is a **frontier model via OpenRouter**; local LM Studio stays supported
    but is documented as best-effort for Verify (see the Lint caveat in `docs/demo.md`).
  - Demo arc is **one-shot migration + one re-verify beat**, not a multi-commit lifecycle.
- OKF §"not an error" already permits unknown additional frontmatter keys, so drift
  metadata is legal in the spec — ticket 03 is a design question, not a spec fight.
- Do not assume unstated requirements — HITL tickets are genuinely HITL.

## Decisions so far

<!-- one line per closed ticket -->

- [Research: Java code exploration tool surface](issues/01-code-exploration-tool-surface.md) —
  existing primitives suffice (whole 22-file Spring tree is ~5.8K tokens; no AST parser
  needed). The real risk is being confidently wrong, not running out of context: grepping the
  documented `/api/v1/invoices` returns one hit inside a deprecated, unreachable class, so
  **Verify must prove reachability before accepting a documented claim**. Two required tool
  changes: recursive listing (41 `list_dir` calls vs `MAX_ITERATIONS` 40 is a hard blocker) and
  an advisory `grep` result cap. Full measurements in
  [the asset](assets/01-code-exploration-tool-surface.md).
- [Grilling: Verify Operation design](issues/02-verify-operation-design.md) — fourth Operation,
  **read-only** (no `write_file`, like Query) over a new read-only `code/` root; findings are
  applied by a deterministic human-gated `y/n` step, not by the model. **One page per call**
  (a shared iteration budget across pages would exhaust and report "no drift found" — a silent
  false negative). Reachability enforced by the **output schema**: every finding carries a
  found-at and a separate reachable-from citation. Four outcomes: `confirmed` / `drifted` /
  `unreachable` / `undetermined`. Commit stamp read from `.git/HEAD` in Python — ADR 0004
  forbids mutating git, not reading it. Recorded as
  [ADR 0018](../../docs/adr/0018-verify-operation.md); `CONTEXT.md` updated.
- [Grilling: OKF drift & provenance schema](issues/03-okf-drift-schema.md) — drift lives **on
  the concept page**: four flat frontmatter keys (`status`, `verified_at`, `verified_against`,
  `source_docs`) plus a `# Verification` section replaced wholesale on each re-verify. `status`
  is **worst-wins** (`active` / `drift_detected` / `unverified`); **Verify never sets
  `deprecated`** — that stays human. Original prose is never rewritten; the stale claim survives
  verbatim under a `[DEPRECATED] `-prefixed heading, because a retriever surfacing that same
  paragraph undecorated *is* the demo's contrast. Frontmatter must stay flat — `clean_frontmatter`
  mangles nested mappings. Recorded as [ADR 0019](../../docs/adr/0019-okf-drift-schema.md).
- [Grilling: demo scenario content design](issues/04-demo-scenario-content-design.md) — build
  spec in [the asset](assets/04-scenario-content-design.md); the Java tree is ticket 01's
  measured prototype, kept as [a script](assets/04-prototype-tree.py). **Two** 2019 `.docx`
  files — a design doc and a runbook that independently repeats the stale REST claim, so naive
  retrieval finds two corroborating sources for the wrong answer. **Five claims covering all
  four outcomes**, including a control claim that is still true and an undetermined one.
  Re-verify beat: drop the `AUTHORISED` guard in `capture`, flipping that control claim
  `confirmed → drifted` and the page `active → drift_detected` live. Q&A: two onboarding
  questions plus one audit question.
- [Task: build the Verify Operation](issues/07-build-verify-operation.md) — **built; 117 tests
  pass, no new mypy errors.** `code/` root (read-only for free — the existing "writes only under
  `wiki/`" rule already covered it), recursive `list_dir`, announced `grep` cap, `okf.apply_findings`
  (three string ops, no judgment), `Operations.verify`/`verify_all`, Router `verify_page`/
  `verify_wiki` + deterministic `apply_pending_records`, REPL `y/n`, both MCP tools, Query prompt
  nudge. `MAX_ITERATIONS` 40 → 60. `git_head` checked against the real repo. Watcher auto-verify
  answered **no** — it would fire before the ingest's own writes are approved.

- [Task: .docx ingest path](issues/05-docx-ingest-path.md) — **built; `wikiagent/docx_reader.py`,
  10 tests.** Seam is `read_file` (extension dispatch), not a new primitive, so nothing in the
  prompts or tool specs mentions Word. The trap was `grep`: a `.docx` is a zip, so it was being
  skipped on `UnicodeDecodeError` and returning a tree scan that silently omitted the demo's own
  documents — both call sites now share one helper. Tables convert in document order (python-docx
  exposes paragraphs and tables as separate collections). Watcher needed no change. Recorded as
  [ADR 0020](../../docs/adr/0020-docx-sources.md).
- [Fix: SVN migration REPL](../../wikiagent/agent.py) — found while attempting the ticket 08
  live run, not scoped by any ticket. Two bugs in the shared Ingest/Router path (also used by
  the Meridian demo): (1) `run_tool_loop`'s `required_tool` nudge — a weak model narrating
  "I will now write the page..." with no tool call used to read as a finished Ingest; it now
  gets told to call the tool instead of ending early. (2) `Router.watcher_notes` /
  `note_watcher_ingest` — the router had no memory of watcher-triggered ingests (they bypass
  `handle()`), so a status question like "did that finish?" read as a request to re-ingest.
- [Task: author the demo corpus](issues/06-author-demo-corpus.md) — **built.** `demo/code/`
  (prototype tree verbatim — the contract's `file:line` citations still hold) with an aggregator
  pom; `mvn -q compile` passes on Maven 3.9.16 / JDK 25. `demo/sources.legacy/`: two tracked
  `.docx` generated by `scripts/make_legacy_docs.py`. Two gotchas: `mvn test` needs **both**
  `mockito.version` and `byte-buddy.version` overridden on a JDK past 21, and `git_head` had to
  learn to search upward for `.git` or every finding in this demo would stamp `unknown` and the
  re-verify beat would have no commit to flip against (ADR 0018 amended).

## Not yet specified

- ~~How the JDK/Maven prerequisite is handled in the walkthrough and in CI/tests~~ — settled by
  ticket 06: the tree genuinely compiles (and its tests pass), confirmed by hand on Maven 3.9.16 /
  JDK 25, but **nothing in the Python test suite shells out to Maven**. The build is credibility a
  reviewer can check, not a gate; a JDK is a prerequisite only for whoever wants to check it.
- Whether `demo-legacy.md` also runs on the local backend, or xWiki only.

## Out of scope

- **A real vector RAG baseline arm** (Qdrant/Milvus/embeddings + eval harness) — ruled out
  during charting; the contrast is made in prose.
- **A real SVN server** (svnserve/`file://` repo with genuine history) — provenance is
  metadata only.
- **Retiring the Meridian demo** — it stays as the happy-path walkthrough.
- **Multi-commit drift lifecycle** — one re-verify beat only.
- **A stakeholder-facing deck / non-technical narrative artifact** — the walkthrough is the
  deliverable.
- **[Ticket 08 — walkthrough + live end-to-end verification](issues/08-walkthrough-and-live-verification.md)**
  — closed unresolved 2026-07-27, superseded. Its deliverable is captured output, and the
  [Presentable Legacy Demo map](../presentable-legacy-demo/MAP.md) changes the corpus, the
  link handling, and the generated page format out from under it. Absorbed by
  [that map's ticket 13](../presentable-legacy-demo/issues/13-live-run-and-walkthrough.md).
  This map's route ends here with everything else closed; the walkthrough is written there.
