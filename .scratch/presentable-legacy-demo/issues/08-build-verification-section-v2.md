# Task: build Verification section v2

Labels: wayfinder:task
Status: closed (2026-07-27)
Blocked-by: 06-verification-section-v2, 14-log-fidelity
Map: ../MAP.md

## Question

Implement ticket 06's design: embedded code excerpts beside findings, and page status in the
`index.md` catalog.

Touch points already identified:

- `okf.apply_findings` — where a finding becomes page text. The excerpt slice belongs here or
  immediately beside it; it is three string operations plus a file read, no judgment (the old
  map's ticket 07 kept `apply_findings` judgment-free on purpose — keep it that way).
- `okf.index_entry` (`wikiagent/okf.py:92`) — already parses frontmatter for `title` and
  `description`; the badge reads `status` from the same place.
- `agent.ensure_index_entries` (`wikiagent/agent.py:354`) — **append-only today**. Ticket
  06's part B crux: a badge that never refreshes is a badge that lies. Whatever 06 decided,
  this is the function that changes, and its docstring's promise ("only ever APPENDS …
  never removes or reorders, so it's safe to run after any Operation") is a contract three
  call sites rely on. If that promise breaks, check Ingest, Lint, and the answer-filing step.
- Reading the excerpt means reading from the **Code Root** (`CODE_DIR`), which is read-only
  to the agent and a different tree from the Wiki Store. Use the existing primitive path, not
  a bare `open()`.

Constraints:

- Tests, no new mypy errors.
- Both backends. Fenced code blocks inside a page body pass through `_to_xwiki_markdown` —
  which currently only looks at a **leading** `---` frontmatter block, so a body code fence
  should be untouched, but a page that starts with one is worth a test.
- The excerpt must degrade visibly, never silently, when the cited line is wrong (ticket 06
  question 3).

### Folded in from ticket 14: derived `log.md` entries

[Ticket 14](14-log-fidelity.md) decided `log.md` should stop trusting the model's narration of
what it wrote. Design, folded in here because it touches the exact functions this ticket already
changes:

- **`Primitives` gains a per-Operation write accumulator** — a list `write_file` appends the
  `rel` path to on every successful call, reset at the start of each Operation invocation (the
  same lifecycle `self.prims` already has per Router turn).
- **`append_log` becomes hybrid**: the model still supplies its prose sentence (readability
  preserved), but the entry the primitive actually writes appends a mechanical
  `wrote: path1, path2, ...` line sourced from the accumulator — never from what the model
  claims. This is what would have caught ticket 01's four-claimed/three-written gap directly in
  `log.md`, instead of requiring a manual `store.walk()` cross-check.
- **Backstop writes get logged too, deterministically, no model sentence needed**:
  `ensure_index_entries` already produces its own summary string when it adds entries — call
  `append_log` with it (and the accumulated `wrote:` list) right there, the same treatment as
  the model's own entries. Extend the same pattern to `apply_pending_records`'s Verify-apply
  writes as part of this ticket's other changes to that path (the badge refresh).
  `refresh_stored_links`'s sweep stays **unlogged** — it round-trips pages byte-for-byte
  (link promotion, not new content) and already reports dangling links inline.
- **Not in this ticket's scope**: wiring the same pattern into ADR 0022's supersession apply
  step — that lands in ticket 07, as a small follow-on once this mechanism exists, not new
  design work.
- **The four already-live false `log.md` entries need no repair**: ticket 09's setup script
  wipes the xWiki space and `demo/wiki/` before re-ingesting, and ticket 05 re-authors the whole
  corpus from scratch. They disappear the next time setup runs, and every ingest after this
  ticket lands uses the derived form.
