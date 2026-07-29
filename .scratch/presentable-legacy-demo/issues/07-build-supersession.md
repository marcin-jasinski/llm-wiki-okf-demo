# Task: build supersession

Labels: wayfinder:task
Status: closed (2026-07-27)
Blocked-by: 04-supersession-schema
Map: ../MAP.md

## Question

Implement whatever ticket 04 designed. Not specified here — ticket 04 owns the decisions;
this ticket owns the code, and deliberately stays empty until it has something to build.

Standing constraints it will have to respect regardless of what 04 decides:

- **Flat frontmatter only** — `clean_frontmatter` mangles nested mappings (ADR 0019).
- **The model decides what, deterministic code decides how it lands.** `okf.apply_findings`,
  `ensure_index_entries`, the REPL `y/n` gate. Do not let a supersession write land straight
  from a model tool call.
- **Verify stays read-only** (ADR 0018 — no `write_file`).
- **Both Wiki Stores.** Anything written to frontmatter passes through ADR 0016's xWiki
  frontmatter fencing; anything written as a link passes through ADR 0017's rewriting (and
  whatever ticket 02 changes there). Test on both backends, not just local.
- Tests, and no new mypy errors — the bar the old map's build tickets held.

**Then hand-test the live path.** This is the beat that runs once, in front of people, on a
document the model has never seen. Ticket 13 captures it; this ticket is where it is first
proven to work at all.

### Small follow-on from ticket 14

Once ticket 08 lands the derived-`log.md` mechanism (`Primitives`' write accumulator, hybrid
`append_log`), wire `record_supersession`'s deterministic apply through it too — the same
`append_log` call other apply steps make, no new design. Do this after ticket 08, not before.
