# Task: author the `domains/policy/` pack and its corpus

Labels: wayfinder:task, ready-for-agent
Status: closed
Blocked-by: issues/01, issues/02
Map: ../MAP.md

## Goal

A second domain pack that is plainly not software, thin enough to author in a day, and real
enough that one ingest and one Verify produce a finding an audience understands without being
told what to look at.

**Subject: a company staff handbook.** The Evidence Tree holds the signed, published policy
documents; the wiki holds the derived "how we actually work here" pages. Drift is legible at
a glance — the wiki says 20 days leave, the policy document says 25.

## Scope

**`domains/policy/`** — the pack itself. Expected to be small: an `evidence.md` one-liner
("the current signed policy documents as published by People Ops") and a `verify.md` that
states what counts as proof a policy is in force. Everything else should fall back to the
built-in. **If it does not, that is a finding**: a pack needing four overrides means a
built-in prompt is still carrying a software assumption, and that belongs back in ticket 01
or 02 rather than being papered over here.

**A wiki `AGENTS.md`** for this domain — page kinds, directory/type table, title rules. Model
it on `demo/wiki/AGENTS.md`'s structure, not its content. Likely kinds: `policies/`,
`procedures/`, `roles/`, `sources/`. Keep it to four or five; the Meridian one has seven and
that is the ceiling, not the target.

**Three source documents** to ingest — the kind of thing a company actually writes: an
onboarding note, a team-wiki page someone wrote from memory, a manager's summary email. They
are secondary accounts, which is the point: they are what the wiki gets built from, and they
are what drifts.

**A small evidence tree** — four or five published policy documents. Between them they must
support at least:

- one **`drifted`** finding — a source document states a figure or rule the signed policy
  contradicts. This is the demo beat; make it a number, not a nuance.
- one **`unreachable`** finding — a policy that is published and current on its face but that
  nothing triggers and no procedure references. This is the outcome ADR 0026 leaned on hardest
  when arguing the schema generalizes; if this cannot be authored naturally, say so loudly,
  because it undercuts the ADR.
- at least one **`confirmed`**, so the run is not uniformly red.

## Constraints

- **The existing Meridian content moves at most, and preferably not at all.** If a
  `domains/software/` directory is worth creating, it holds only pack files; the corpus,
  `demo/code/` and the scripts stay where they are. Out of scope: restructuring the demo.
- **No new setup script.** Swapping domains should be editing `.env`
  (`WIKI_DIR`, `RAW_SOURCES_DIR`, `EVIDENCE_DIR`, `DOMAIN_DIR`). If it turns out to need more,
  that is ticket 05's finding to report, not this ticket's to build.
- **Plain markdown sources**, not `.docx`. The `.docx` path is already proven by the legacy
  demo; adding it here buys nothing and costs a generator script.
- Write the expected findings down as **predictions**, clearly labelled. Ticket 05 replaces
  them with real captured output — the presentable-legacy-demo map's ticket 10 did exactly
  this and it worked well.

## Deliverable

- `domains/policy/` (pack), a wiki `AGENTS.md`, three sources, four or five evidence
  documents, and a short `README.md` in the pack naming the `.env` values to set.
- A written list of predicted findings for ticket 05 to check against.
- Any built-in prompt that had to be overridden **because it still assumed software**,
  reported back to ticket 01 or 02 rather than worked around.
