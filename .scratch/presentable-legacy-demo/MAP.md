# Map: Presentable Legacy Demo — six docs, live links, code on the page

Labels: wayfinder:map
Status: open (charted 2026-07-27)
Children: issues/01 … issues/15

## Destination

The legacy-code-alignment demo, **presentation-grade and live-verified**, for a live
technical audience (no fixed date — quality bar over deadline):

- a **6-document** Payments & Invoicing corpus — 5× 2019 `.docx` pre-ingested before the
  audience arrives, plus 1× **2024 markdown correction doc ingested live on stage**;
- **every stored cross-link clickable on both backends** (currently 404s in the xWiki UI);
- concept pages carrying **real embedded code excerpts** beside each Verify finding, not
  just `file:line` strings;
- `index.md` doubling as a **trust dashboard** — page status visible in the catalog;
- **explicit supersession** frontmatter recording the 2019 → 2024 lineage, so the wiki
  states the relationship rather than leaving the reader to infer it.

Done = `docs/demo-legacy.md` rewritten with **real captured output from an end-to-end run**
against the live xWiki on a frontier model. This map **absorbs ticket 08** of the
`legacy-code-alignment` map (that ticket's live run would have captured output this map
immediately invalidates).

## Notes

- **Execution is in scope for this map.** Task tickets build; they do not merely decide.
- Follow-up to the `legacy-code-alignment` map (2026-07-26), which built the Verify
  Operation, `.docx` ingest, and the 2-doc corpus. This map extends that work — it does not
  rebuild it. Read that map's Decisions-so-far before starting any ticket here; its gotcha
  notes were the most reused part of that tracker.
- Specs in-repo: `docs/concepts/okf_spec.md` (OKF v0.1), `docs/concepts/llm-wiki.md`.
  Vocabulary: `CONTEXT.md`. Decisions: `docs/adr/0001–0024` (next free number: **0025**).
- New architecture-shaping decisions become ADRs. Use /domain-modeling; add new vocabulary
  to `CONTEXT.md`.
- Skills per ticket type: /research, /grilling, /domain-modeling, /prototype, /tdd on build
  tickets.
- **Risk concentration:** ticket 04 (supersession) is the only genuinely new agent
  capability in this map. Everything else is content, a bug fix, or presentation. If the map
  slips, it slips there.
- **Charting decisions (pre-ticket, from the 2026-07-27 grilling session):**
  - *No new Java.* The claims for the 3 new docs are mined from the existing 745 lines /
    22 files — the data model, Kafka + consumer config, `InvoiceController`'s GET-only API
    surface, error handling, the test files. A third Maven module was considered and ruled
    out: new code the audience never sees.
  - *The existing 2 `.docx` stay.* They carry the proven 5-claim contrast; 3 new docs are
    additive.
  - *The 6th doc is a **2024 correction**, not another 2019 drifter* — it says invoicing
    moved to Kafka. The arc completes on "the wiki heals", not just "we found rot".
  - *The 6th doc is **markdown**, not `.docx`* — realistic for a 2024-era org, and it
    exercises both readers in one demo at zero build cost (`read_file` already dispatches
    on extension, ADR 0020).
  - *Supersession is **explicit**, not left to the reader.* Code-adjudicates-only (both
    claims on the page, Verify picking a winner) was considered and rejected as too subtle
    on stage. This is what makes ticket 04 a real build.
  - *The 5 baseline docs are pre-ingested before the demo starts.* Only the 6th is ingested
    live. This is the user's stated stage plan and it de-risks the timing question.
- Do not assume unstated requirements — HITL tickets are genuinely HITL.

## Decisions so far

<!-- one line per closed ticket -->

- [Diagnose: stored cross-links 404 in the xWiki UI](issues/01-diagnose-broken-cross-links.md) —
  **link integrity, not link format.** ADR 0017's rewriting is correct end to end (verified
  live: 3 of 4 catalog links resolve, content round-trips byte-for-byte). The 404 is a
  catalog entry for `services/payments-invoicing-integration.md`, **a page that exists
  nowhere** — the model narrated writes it never made (`log.md` names 7 concept pages; 3
  exist), and `_rewrite_links_out` promotes the dead href into a confident live URL. The
  sting: **nothing can repair it** — `_check_index_keeps_links` rejects any index write that
  drops an existing link and can't tell a dead entry from a good one, while
  `ensure_index_entries` only appends. So ticket 02 needs a *repair* path, not a *validate*
  one. Second, independent cause found: **`LINK_RE` requires the href to end in `.md`**, so a
  `#fragment` link is never rewritten and ships raw — untriggered today, but tickets 06/08 add
  the `# Verification` anchor that invites it. Ruled out: case/name transformation, nested-space
  URL depth (fine at 3), `_to_xwiki_markdown`.
- [Task: every stored cross-link clickable, on both backends](issues/02-clickable-cross-links-both-backends.md) —
  **fixed, live-verified, [ADR 0021](../../docs/adr/0021-stored-link-integrity.md).** All three
  halves shipped, plus a fourth problem Half A would have *created*: promotion happens once at
  write time and nothing revisits a stored link, so "only promote a live target" would have left
  every forward-reference an Ingest writes — i.e. most cross-links — permanently inert.
  `agent.refresh_stored_links` is the repair path ticket 01 said was missing: after Ingest, Lint
  and answer-filing it re-stores every page, so **write order no longer decides a link's fate**.
  `LINK_RE` now matches the `#fragment` by lookahead, so anchors survive onto the live URL and
  the two membership tests needed no change. `LocalStore` gained the same write/read seam
  (relative on disk, bundle-relative to every caller). Live: forward-ref → 200, anchor → 200,
  ghost → not promoted. **Still open by design:** a dangling link renders as a link and 404s on
  click — never auto-deleted (OKF §5.3), now *removable* and *reported by name* after every
  write Operation; pruning the real one is ticket 05's call. Measured: `walk()` 480 ms vs a
  1462 ms write (+33%/write), sweep ≈2 s/page — a number ticket 11 must count.

- [Grilling: explicit supersession — schema, owner, and the 2024 correction doc](issues/04-supersession-schema.md) —
  **[ADR 0022](../../docs/adr/0022-explicit-supersession.md).** Claim-level, via a distinct
  `[SUPERSEDED]` heading tag (not `[DEPRECATED]` — the two facts are independent and can share a
  heading). Two flat frontmatter pointers, `superseded_by`/`supersedes`, orthogonal to `status`
  (not a fourth worst-wins value). Ingest detects it as a model judgment; a new structured tool
  `record_supersession(old_page, section, new_page)` dispatches to a deterministic apply
  function (sibling to `okf.apply_findings`) so the model never freehand-edits the old page.
  **Gated** — the one Ingest write with a human y/n, because `router.py` confirms Ingest has no
  existing confirmation step at all, and this is the first time Ingest structurally edits an
  already-published page. Provenance needs no new schema (`source_docs` already generic — clears
  the map's fog item). Content: the 2024 doc's only job is correcting claim 1 ("Invoice
  creation"), no new claim — chosen so the doc correction and Verify's independent code reading
  agree on stage. **Handback to ticket 06:** the index badge design must decide how the catalog
  surfaces `superseded_by`/`supersedes`; this ticket only fixed that it's orthogonal to `status`.

- [Grilling: what the 3 new 2019 docs claim](issues/03-claim-set-new-legacy-docs.md) — build
  spec: [`assets/03-new-docs-claim-set.md`](assets/03-new-docs-claim-set.md). Three genres — data
  model reference, API/integration contract, incident postmortem — carrying five new claims mined
  from real unmined surface (`PaymentStatus.REFUNDED` unreachable, `capture` returns `422` not the
  documented `400`, no Kafka dead-letter handling despite a claimed fix, idempotent invoice
  creation confirmed, an undetermined PagerDuty refund alert). 10 claims across 6 docs total, all
  four outcomes still represented. **Cross-document pair for ticket 10**: the refund-unreachable
  claim + the refund-alert claim — combined, the alert monitors a code path that was never built.
  Provenance matches the existing pair's authors/vintage. No collision with ticket 04's
  supersession (claims 6–10 don't touch claim 1).

- [Grilling: Verification section v2 — embedded code excerpts and index status badges](issues/06-verification-section-v2.md) —
  **[ADR 0023](../../docs/adr/0023-verification-section-v2.md).** Excerpts: fixed line window
  (no brace-matching, keeps ticket 01's "no parser needed" conclusion), both citations excerpted
  when both resolve, degrade visibly on a bad citation (never drop the finding), bullets stay the
  container (structural — fenced code can't nest in a CommonMark table cell). Badges: emoji
  prefix (🟢/🔴/🟡/⚫), a §6 extension not a conformance issue, **bare when `status` is absent**
  (guards Meridian's never-verified pages from a false badge), **targeted refresh at apply time**
  (new function, sibling to `ensure_index_entries`, rewrites only the touched page's line — keeps
  the append-only contract intact elsewhere). Emergent win: the re-verify beat now visibly flips
  a catalog badge green→red. **Handback to ticket 12:** confirm Meridian's catalog stays bare.

- [Grilling: `log.md` claims writes that never happened](issues/14-log-fidelity.md) — **build,
  hybrid.** OKF §7 imposes no constraint (prose, no content rule) — a local trust decision.
  `append_log` keeps the model's prose sentence but appends a mechanical `wrote: ...` line from
  a new `Primitives` write accumulator, never trusting the model's own claim. Backstop writes
  (`ensure_index_entries`, `apply_pending_records`) get logged the same way, deterministically;
  `refresh_stored_links`'s repair-only sweep stays unlogged. The four already-live false entries
  need no repair — ticket 09's setup wipes and ticket 05 re-authors from scratch. **Folded into
  [ticket 08](issues/08-build-verification-section-v2.md)** (now also blocked on this ticket);
  **[ticket 07](issues/07-build-supersession.md)** gets a small follow-on once 08 lands it.

- [Task: build Verification section v2](issues/08-build-verification-section-v2.md) — **built.**
  `okf._code_excerpt` slices a ±3-line window from `code_dir` beside a resolvable found_at/
  reachable_from citation, indented under the finding's bullet (fenced block, not a table —
  ADR 0023); a citation that names a `path:line` but doesn't resolve gets an explicit
  "(excerpt unavailable — line not found)" marker, never a dropped finding. `okf.STATUS_BADGE` +
  `okf.index_entry` add the emoji prefix, bare when `status` is absent. New
  `agent.refresh_index_badges(prims, rels)` is the targeted-refresh sibling to
  `ensure_index_entries` — rewrites only the named entry's badge, called from
  `apply_pending_records` after each page write. Ticket 14's hybrid `append_log` landed here
  too: `Primitives` gained a `_writes` accumulator (`reset_writes()`/consumed-on-log), and
  `ensure_index_entries` now takes `prims` (not `store`) so it can log its own backstop write
  deterministically. 118+ tests added/updated; no new mypy errors.
- [Task: build supersession](issues/07-build-supersession.md) — **built.** New
  `okf.apply_supersession`/`okf.mark_supersedes` (siblings to `apply_findings`, sharing a
  refactored `_prefix_heading` with `[DEPRECATED]` — the two tags nest, neither ever drops the
  other). `record_supersession` is Ingest-only, dispatched by a new `Operations._ingest_dispatch`
  that queues to `self.pending_supersessions` rather than touching a file. `Router.run_ingest`
  hands the proposal off to `router.pending_supersessions`, gated by a new REPL y/n
  (`maybe_prompt_supersede` / `apply_pending_supersessions`) — **not** reset at the top of every
  `handle()` turn like `pending_records`, because ingest can also run from the watcher thread
  outside any turn, and an unconditional reset would silently drop a background proposal before
  a human ever saw it. **Found and fixed in the same pass:** `QUERY_PROMPT` told the model to
  watch for `status`/`[DEPRECATED]` but said nothing about `superseded_by`/`[SUPERSEDED]` —
  ticket 10's own check caught this; fixed directly (one mirrored paragraph) rather than handed
  back, since it was the same shape of prompt addition already proven for `status`. **Still
  needs a live hand-test** (this ticket's own ask) — done in code and by scripted tests only; no
  live xWiki + frontier-model run was performed this session.
- [Task: author the 6-document corpus](issues/05-author-six-doc-corpus.md) — **built.**
  `scripts/make_legacy_docs.py` extended for docs 3–5 (data model reference, API contract,
  incident postmortem), claims 6–10 verified present verbatim against the current `demo/code/`
  tree (line numbers in ticket 03's asset checked, not assumed). Doc 6
  (`demo/sources.legacy.extra/payments-invoicing-correction-2024.md`) mirrors Meridian's
  `sources.baseline`/`sources.baseline.extra` split, named to match (`sources.legacy` /
  `sources.legacy.extra`). Sanity-checked by hand: `docx_to_markdown` on all three new files,
  the `.docx` grep trap re-confirmed against all five `.legacy` files, tables/lists round-trip.
  No full demo arc run — that is ticket 11/13's job, not this one's.
- [Task: one-command demo setup](issues/09-one-command-demo-setup.md) — **built.**
  `scripts/setup_legacy_demo.py` wraps `reset_sources.py` + (xWiki-only) `reset_xwiki.py` +
  baseline ingest into one entry point; `--verify` (off by default) additionally runs Verify
  and applies findings so the baseline starts green. Reports page count and catalog
  non-emptiness, exits non-zero on an empty result. The reset+ingest logic is unit-tested
  against fakes; `main()` itself (real `build()`, real reset scripts) is deliberately
  untested — it always targets the real `demo/` tree and a possibly-live xWiki space, which
  this session did not execute against a real backend (see "What this session could not do"
  below).
- [Grilling: the expanded Q&A set](issues/10-expanded-qa-set.md) — build spec:
  [`assets/10-qa-question-set.md`](assets/10-qa-question-set.md). Five questions (up from
  three): onboarding, invoicing-down, supersession-direct, the ticket-03 cross-document refund
  pair, and the audit question — each with a reasoned (not measured) naive-retrieval contrast.
  Confirmed ticket 03's cross-document pair exists (claim 7 + claim 10) rather than inventing
  one. All expected answers are predictions; ticket 13 replaces them with real captured output.

## What this session could not do

Tickets 11, 12, and 13 all require a live xWiki instance plus real, paid frontier-model API
calls (OpenRouter) — an actual ingest/verify/query run against production-shaped infrastructure,
not something to trigger unattended. `.env` in this repo is already configured for the real run
(`WIKI_BACKEND=xwiki`, a real `MODEL_NAME`), so executing `scripts/setup_legacy_demo.py` or any
live Operation for real would wipe the live xWiki space and spend real API credits — both
require the user's explicit go-ahead, not an agent's own judgment call. Everything these three
tickets depend on (05, 07, 08, 09, 02, 14, and now 10) is built and unit-tested; what remains is
genuinely the live, on-stage beat itself.

## Not yet specified

- **Whether `verify_wiki` needs concurrency.** ADR 0018 makes one LLM call per concept page
  deliberately (a shared iteration budget would silently exhaust and report "no drift
  found"). Six docs could yield 15–20 pages, each independently exploring a ~5.8K-token code
  tree — potentially many minutes. Ticket 11 measures it; only that number decides whether
  anything is built here. Parallelising the loop *and* the REPL's `y/n` apply gate is a real
  build with real risk, so it is not ticketed on a guess. **Ticket 02 added a second, smaller
  candidate to the same measurement:** its post-Operation link sweep costs ≈2 s/page of REST
  against the live instance, so at 15–20 pages that is 30–40 s per write Operation on top of
  the LLM time. Same rule applies — ticket 11's number decides, nothing is built on a guess.
- **Whether `docs/demo-legacy.md` also documents a local-backend run**, or stays xWiki-only.
  Inherited from the old map.
- **What the pre-demo state actually is.** The 5 baseline docs are pre-ingested, so the
  audience sees a wiki that already exists. Whether they should also already be *verified*
  (green pages, so the live drift stands out) or *unverified* (so Verify runs live on
  something) is a staging decision that ticket 13 will have to make, and ticket 09's setup
  script has to be able to produce whichever state is chosen. Ticket 02 adds one input: the
  live `WikiDemo` space still holds pages stored under the pre-ADR-0021 link form, including
  the promoted ghost entry, so whether setup **wipes and re-ingests** or **repairs in place**
  is part of the same decision.

## Out of scope

Carried forward from the `legacy-code-alignment` map (still out of scope here):

- **A real vector RAG baseline arm** — the contrast stays prose, argued not measured.
- **A real SVN server** — provenance is metadata only.
- **Retiring the Meridian demo** (`docs/demo.md`) — it stays as the happy-path walkthrough.
  Ticket 12 checks it still holds; it does not replace it.
- **Multi-commit drift lifecycle** — one re-verify beat only.
- **A stakeholder-facing deck / non-technical narrative artifact.**

New, ruled out during this map's charting:

- **[Ticket 08 of the `legacy-code-alignment` map](../legacy-code-alignment/issues/08-walkthrough-and-live-verification.md)**
  — superseded, closed unresolved. Its live run would capture output against the 2-doc
  corpus and the broken links this map is about to change. Its content is absorbed by
  [ticket 13](issues/13-live-run-and-walkthrough.md); its setup notes and gotchas remain
  worth reading.
- **A third Maven module** (`ledger`/`refunds`) to give new docs their own subsystem — the
  existing 745 lines have far more unmined verifiable surface than the corpus needs.
- **Doc-vs-doc contradiction detection** as an agent capability — no Operation owns it
  (Lint is structural-only per ADR 0007; Verify is docs-vs-code), and ticket 04's explicit
  supersession covers the one case this demo actually needs.
- **Clickable `file:line` citations pointing at a repo host** — considered alongside
  embedded excerpts in ticket 06 and dropped: it needs a repo-host base URL the demo has no
  config for, and on stage nobody clicks, they read.
