# Task: build the Verify Operation

Labels: wayfinder:task
Status: closed (2026-07-26)
Blocked-by: — (02-verify-operation-design, 03-okf-drift-schema both closed 2026-07-26)
Map: ../MAP.md

## Post-review fixes (2026-07-26)

Code review found one real defect and three gaps against ADR 0019, all fixed before commit:

- **`[DEPRECATED]` was applied on any finding that named a section, including
  `confirmed` ones.** That collapses `confirmed` into `drifted` — the conflation ADR 0018's
  four outcomes exist to prevent — and it would have defaced the demo's control claim,
  stamping "stale" on the one section deliberately engineered to still be true. Gated on
  `okf.SUPERSEDING` (`drifted`/`unreachable`); the Verification bullet now reads "concerns
  section" rather than "supersedes section" for the others. Two tests pin it.
- **`source_docs` was a parameter nobody passed.** Wrong actor: provenance is known at
  *Ingest* time, not Verify time, and `apply_findings` already preserves every frontmatter
  key it doesn't own. Parameter deleted; `INGEST_PROMPT` now asks for the revision block to
  land in `source_docs:`, which is how ADR 0019's audit trail actually gets written.
- **`log.md` recorded a status with no tally** (ADR 0019's example has one). It now logs the
  same `summarize()` line the REPL prints.
- **Successor cross-link** (ADR 0019 §Links): `code_says` now asks for a bundle-relative link
  to the replacement page *if the model has actually seen it*, so `LINK_RE` counts it.

Also extracted `okf.concept_pages(store)` — the "every .md that isn't reserved" comprehension
was duplicated in `ensure_index_entries` and `verify_all`.

## Question

Implement Verify as designed in ticket 02, writing the drift representation designed in
ticket 03.

Shape is fixed by [ADR 0018](../../../docs/adr/0018-verify-operation.md) — read it first.

- The read-only code sandbox root: `CODE_DIR` config, `code/` virtual path routing in
  `_split`, and a test proving `write_file` cannot reach it (mirror the existing `sources/`
  enforcement tests). Always local disk, even when `WIKI_BACKEND=xwiki`.
- `verify(page)` — one page per call, no `write_file` in its tool list — plus a deterministic
  loop for "verify the whole wiki" so each page gets a fresh iteration budget.
- The **structured finding schema**: four outcomes (`confirmed` / `drifted` / `unreachable` /
  `undetermined`), each finding requiring a "found at" citation and a separate "reachable
  from" citation. The schema is what enforces the reachability check — get it wrong and the
  Operation silently regresses to confidently-wrong output.
- The **deterministic apply step**: `y/n` in the REPL, applying the drift record per
  [ADR 0019](../../../docs/adr/0019-okf-drift-schema.md) without the LLM. Follow
  `Router.file_last_answer()` / ADR 0014's shape. Three string operations: set the four
  frontmatter keys (flat scalars/lists only — `clean_frontmatter` mangles nested mappings),
  replace the `# Verification` section wholesale, and prefix any named heading with
  `[DEPRECATED] `. Test that re-verifying twice does not duplicate the section.
- The **git HEAD reader**: read `.git/HEAD` and the ref it points at, in Python. No
  subprocess, no LLM tool. Handle the not-a-repo case as an unknown stamp, not an error.
- Router exposure + MCP server exposure, matching the other three Operations.
- **Decide while building** (graduated from map fog): does the background watcher auto-run
  Verify on the pages an ingest just wrote, or does Verify stay explicitly invoked? ADR 0018's
  per-page budget makes auto-verify affordable; the open question is demo latency and whether
  an unprompted drift report is welcome or noisy.
- `README.md` says the agent has "exactly three" Operations in two places — update it.
- **`QUERY_PROMPT` nudge** (graduated from map fog): no structural Query change is needed —
  ADR 0019 puts `file:line` citations in the page body as text, so Query surfaces them just by
  reading the page. What it does need is an instruction to *report a page's verification
  status* when answering from a `drift_detected` page, rather than quoting the stale claim as
  current. Small prompt edit; the demo's audit-ready answers depend on it.
- **Recursive listing for the code root** — required, per ticket 01: `list_dir` is one level
  per call and enumerating a two-module Spring tree took **41 calls** against a
  `MAX_ITERATIONS` of **40**, so directory walking alone exhausts the loop. `rglob` is already
  imported in `primitives.py` for `grep`; this is about a one-line change.
- **An advisory result cap on `grep`** with an explicit "N more hits, narrow your pattern"
  notice. It is currently unbounded. Truncation must be announced, never silent.
- No AST parser / symbol index — measured as unnecessary (ticket 01).
- `MAX_ITERATIONS` headroom — Lint already needed 25→40; code exploration is likely worse.
- Tests per /tdd: drift found, no drift (the control case must stay quiet), cannot-tell,
  code root missing. Mypy clean, matching the existing bar.

Live-model verification is ticket 08's job, not this one.

## Comments

**Resolution (2026-07-26)** — built. **117 tests pass** (30 new in `tests/test_verify.py`);
mypy shows only the two pre-existing stub warnings that are already on `master`
(`yaml`, `markdown`) — no new errors.

What landed:

- **`primitives.py`** — third root `code/`, read-only for free (the existing rule is
  "`write_file` only under `wiki/`", so nothing had to be added to forbid writes).
  `list_dir(recursive=True)` for both local roots and the wiki store; `grep` gains the `code`
  root and a `GREP_MAX_HITS = 200` cap whose truncation notice says the list is **not a
  complete view** — silent truncation would let the model reason confidently from a partial
  one, which is ticket 01's failure in miniature.
- **`okf.py`** — `page_status` (worst-wins), `render_verification`, `apply_findings`. The
  apply is three string operations and no judgment: set frontmatter, replace the
  `# Verification` section wholesale, prefix named headings with `[DEPRECATED] `.
- **`agent.py`** — `VERIFY_PROMPT`, `git_head`, `parse_record`, `Operations.verify` /
  `verify_all`. `MAX_ITERATIONS` 40 → 60.
- **`router.py`** — `verify_page` / `verify_wiki` tools, `summarize`, and
  `apply_pending_records` (deterministic, mirrors `file_last_answer`).
- **`repl.py`** — `APPLY_PROMPT` y/n after a verification. Factored the existing save prompt
  and the new one onto a shared `_ask` so both keep `_current_prompt` correct for the
  watcher's reprint (the fix from the `repl-ux-fixes` map stays intact).
- **`mcp_server.py`** — both verify tools, returning the JSON record. An MCP host gets the
  audit but never the write, since apply is REPL-side.
- **`QUERY_PROMPT`** — nudged to report a page's verification status instead of repeating a
  superseded claim, and to pass through `path:line` citations.
- Docs: README (three → four Operations, code root in the sandbox paragraph),
  `.env.example` (`CODE_DIR`), ADR 0019 clarified for the mixed-outcome case.

**Gotchas worth keeping:**

- **`Settings` needed `code_dir` defaulted and moved to the end of the dataclass.** Adding it
  as a required field broke three `test_config.py` tests that construct `Settings(**base)`.
  Optional-with-default is also the honest API: a wiki-only setup has no code root.
- **`test_loop_stops_at_max_iterations` hardcoded 50 scripted responses**, so raising
  `MAX_ITERATIONS` to 60 turned it into an `IndexError`. Now derives from `MAX_ITERATIONS`.
- **`git_head` verified against a real repo**, not just the fixture: returns `c4b83674f1`,
  matching `git rev-parse HEAD`. Handles loose refs, packed-refs, detached HEAD, and returns
  `"unknown"` for a non-repo rather than failing.
- **The watcher auto-verify question (graduated fog) is answered: no.** Verify stays
  explicitly invoked. Auto-verifying on ingest would fire before the human has approved the
  ingest's own writes, and an unprompted multi-page verification is exactly the kind of long
  silence the per-page design exists to avoid. Nothing was built for it.
