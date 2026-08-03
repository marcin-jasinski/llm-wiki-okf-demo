# Map: Domain-agnostic agent — prompts as files, an evidence tree, verification on ingest

Labels: wayfinder:map
Status: open (charted 2026-08-03)
Children: issues/01 … issues/05

## Destination

The same agent, pointed at a domain it was not written for, **without editing Python**:

- every system prompt is a Markdown file, overridable per domain by `DOMAIN_DIR`;
- the third tree stops being `code/` and becomes `evidence/` — an authoritative corpus
  whose contents the domain declares;
- Ingest can **request verification** of a page it just wrote, so drift is caught when a
  source lands rather than when someone remembers to ask;
- a second, non-software domain pack (`domains/policy/`) actually runs end to end.

Done = a live run of `domains/policy/` — one ingest, one verification with at least one
non-`undetermined` finding — captured in a walkthrough doc, plus the Meridian demo still
passing unchanged.

## Notes

- **Execution is in scope for this map.** Design is already settled: the grilling session of
  2026-08-03 produced [ADR 0025](../../docs/adr/0025-domain-pack.md),
  [ADR 0026](../../docs/adr/0026-evidence-tree.md) and
  [ADR 0027](../../docs/adr/0027-ingest-requested-verification.md) before any ticket was
  written. Tickets here build; they do not re-decide. Read all three ADRs before starting.
- Vocabulary: `CONTEXT.md` (new terms **Evidence Tree**, **Domain Pack**; **Finding** and
  **Reachability** re-worded). Next free ADR number: **0028**.
- ADRs 0025–0027 **amend** ADR 0018 rather than replacing it. Its four load-bearing
  decisions — read-only Verify, one page per call, mandatory dual citations, deterministic
  human-gated apply — are unchanged and must stay that way.
- **Charting decisions (from the 2026-08-03 grilling session):**
  - *Overrides are optional, not wholesale.* A pack may be one file. Full replacement (the
    demo becoming a pack with all six prompts copied) was rejected on staleness.
  - *`evidence/` is a fixed token, not per-pack configurable.* Keeps `ROOTS` a literal tuple
    and `TOOL_SPECS` a module constant. The pack supplies the tree's *meaning*, not its name.
  - *The findings schema keeps its names.* `unreachable` / `reachable_from` are re-defined,
    not renamed — renaming would migrate every wiki page already carrying an applied
    `# Verification` section.
  - *`wiki/AGENTS.md` stays in the wiki.* Different owner, different lifetime; the wiki stays
    self-describing.
  - *Tool descriptions and nudge strings stay in code.* They are protocol and guard text, and
    every one of them traces to an observed model failure.
  - *Findings from an unattended ingest queue for the next REPL turn.* Auto-applying was
    rejected — it is exactly the authority this project has declined at every prior turn.
- **Risk concentration: ticket 03.** `request_verification` is the only new agent capability
  on this map, and it is an *optional* tool asking the model for a judgment call — the shape
  this codebase has been burned by repeatedly (`required_tool`, `MAX_NUDGES`, the `write_file`
  redirect all exist because of it). Everything else is a rename, a file move, or content.
- Do not assume unstated requirements — HITL tickets are genuinely HITL.

## Decisions so far

<!-- one line per closed ticket -->

- **01** — Prompts live in `wikiagent/prompts/*.md`, resolved per call through `agent.load_prompt`,
  which prefers `$DOMAIN_DIR/<name>.md` and falls back on anything missing or unreadable.
  `TOOL_SPECS` stayed a module constant with an unfilled `{evidence}` slot; `tools_for()` fills it
  per Operation, so `_dispatch`'s whitelist never depends on a file read.
- **02** — The third root is `evidence/`, backed by `EVIDENCE_DIR` (`CODE_DIR` still honoured).
  The findings schema kept every identifier; only `verify.md`'s wording and the rendered labels
  widened. `_evidence_excerpt` grew one branch: a binary evidence document (`.docx`) now
  degrades to "cited file is not plain text" instead of the lie "line not found".
- **03** — `request_verification(page, reason)` queues; the drain runs **last** in Ingest's
  deterministic tail (after `refresh_stored_links`), so each page is read in the state a human
  will see it and nothing after the paid step can change it. `pending_records` is long-lived,
  declining clears it, and a request for a page that was never written is skipped without
  spending an Operation. The built-in `ingest.md` was left unchanged on purpose: ticket 05
  measures whether the tool fires on the shipped design, not on a prompt written to help it.
- **04** — `domains/policy/` overrides **two** files, `evidence.md` and `verify.md`, and
  **neither because a built-in still assumed software** — ticket 02's rewrite already
  generalized `verify.md`. The override buys domain knowledge no built-in could hold: a
  Procedures Register that says which published policies a live procedure actually enacts,
  which is what makes an `unreachable` finding provable by reading rather than by grepping.
  Authoring that outcome naturally took no strain, which is a point in ADR 0026's favour.

## Not yet specified

- **Whether `request_verification` actually fires.** ADR 0027 names this as the map's open
  risk and deliberately does not build the fallback. Ticket 05's live run is what decides;
  if the tool proves unreliable, the deterministic trigger (verify every page whose content
  cites the evidence tree) is a follow-up ticket, not part of this map.
- **What `AUTO_VERIFY=on` costs per ingest in practice.** One extra Verify Operation per
  honoured request. Ticket 05 measures it on the Meridian corpus; only that number decides
  whether the default should flip to off.
- **Whether the policy pack needs its own setup script.** Ticket 04 authors content only.
  If swapping domains turns out to need more than editing `.env`, that is a finding for
  ticket 05 to report, not something to build ahead of.

## Out of scope

- **Retiring or restructuring the Meridian demo.** `domains/software/` is the existing
  content, moved at most; `docs/demo.md` and `docs/demo-legacy.md` stay the primary
  walkthroughs. Ticket 05 confirms they still hold.
- **A per-pack evidence-tree token** (`case-law/`, `policies/`) — ruled out in ADR 0026.
- **Renaming the findings vocabulary** (`not_in_force` / `in_force_by`) — ruled out in
  ADR 0026 on migration cost. Reopen only if a real second domain makes the wording an
  actual obstacle rather than an aesthetic one.
- **Externalizing tool descriptions or nudge strings** — ruled out in ADR 0025.
- **Making the Wiki Store or the Evidence Tree pluggable per domain.** The evidence tree
  stays local disk (ADR 0018, upheld by ADR 0026).
- **A third domain pack.** Two is what proves the seam; three is content maintenance.
