# Task: author the 6-document corpus

Labels: wayfinder:task
Status: closed (2026-07-27)
Blocked-by: 03-claim-set-new-legacy-docs, 04-supersession-schema
Map: ../MAP.md

## Question

Build the corpus the demo runs on: **5 baseline + 1 live**.

| # | File | Format | Vintage | Status |
|---|---|---|---|---|
| 1 | `payments-invoicing-integration-design.docx` | `.docx` | 2019 | **exists** — unchanged |
| 2 | `payments-oncall-runbook.docx` | `.docx` | 2019 | **exists** — unchanged |
| 3–5 | three new documents | `.docx` | 2019 | from ticket 03's spec |
| 6 | the correction doc | **markdown** | 2024 | from ticket 04's spec |

### Where things live

- Docs 1–5 go in `demo/sources.legacy/`, alongside the existing pair.
- Doc 6 needs its own home so it is not swept into the pre-demo bulk ingest. Meridian
  already has this exact shape — `demo/sources.baseline/` (5) plus
  `demo/sources.baseline.extra/` (1) — so mirror it rather than inventing a convention.
  Name it to match.
- `scripts/make_legacy_docs.py` generates the existing two `.docx` (they are tracked in git,
  generated once, not built on the fly). Extend it for docs 3–5. Doc 6 is markdown — it is
  just a file, no generator needed.

### Why markdown for doc 6

Realistic for a 2024-era org that moved off Word, and it exercises both readers in one demo
at zero build cost: `read_file` already dispatches on extension (ADR 0020), so nothing in the
prompts or tool specs changes.

### Watch for

- **The `.docx` grep trap.** The old map's ticket 05 found it: a `.docx` is a zip, so `grep`
  was silently skipping it on `UnicodeDecodeError` and returning a tree scan that omitted the
  demo's own documents. Fixed then, both call sites share one helper — but with three more
  `.docx` in the tree, confirm it still holds rather than trusting it.
- **Tables and bullet lists must convert faithfully.** The endpoint table and the alerts
  table are the two places this already mattered; ticket 03's new claims may add more.
  python-docx exposes paragraphs and tables as separate collections and `docx_reader`
  reassembles document order — re-check that for any new table-heavy doc.
- **Provenance metadata** on all six, per ticket 03 (SVN-style for the 2019 five) and ticket
  04 (whatever it decided for the 2024 one).

### Deliverable

Six tracked files, generator updated, and a sanity ingest of each confirming the text the
agent actually reads matches what was authored. Do **not** run the full demo arc here —
ticket 11 measures it and ticket 13 captures it.
