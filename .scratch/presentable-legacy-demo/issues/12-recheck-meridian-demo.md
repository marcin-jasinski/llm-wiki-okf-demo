# Task: re-check the Meridian demo against the shared-code changes

Labels: wayfinder:task
Status: needs-info
Blocked-by: 02-clickable-cross-links-both-backends, 08-build-verification-section-v2
Map: ../MAP.md

## Question

[`docs/demo.md`](../../../docs/demo.md) — the first flagship demo — changes whether anyone
looks at it or not, because tickets 02 and 08 land in **shared** code:

- link rewriting in the Wiki Store (ticket 02) affects every page Meridian writes;
- `okf.index_entry` and `ensure_index_entries` (ticket 08) are what builds Meridian's catalog
  too, and its walkthrough has a captured beat that turns on exactly this — Lint finding
  `incidents/postmortem-2026-04-12.md` missing from `index.md` and adding a new `## Incidents`
  section.

This ticket exists so that is a checked deliverable rather than a surprise found on stage.

### Do

- Run the Meridian arc (Ingest → Query → Lint, plus the `sources.baseline.extra` beat) on
  both backends and confirm it still behaves as `docs/demo.md` describes.
- Re-capture any output the changes invalidated. The walkthrough's captured blocks are real
  output from real runs (`qwen/qwen3.5-9b` for the ingest/query beats,
  `anthropic/claude-sonnet-4.5` for Lint) — if a badge or a link format now appears in them,
  they are stale and must be re-run, not hand-edited.
- Check the status badge does not read as noise on a wiki that was never verified. Meridian
  has no Code Root and never runs Verify, so **every one of its pages has no `status` at
  all**. Ticket 06 must have decided what an unverified page's catalog line looks like; this
  is where that decision meets a real bundle. If every Meridian entry sprouts a
  "unverified" badge, that is a regression in the first demo to buy polish in the second.

### Explicitly not

Retiring, replacing, or restructuring the Meridian demo — out of scope on both this map and
the last one. It stays as the happy-path walkthrough. This is a regression check.
