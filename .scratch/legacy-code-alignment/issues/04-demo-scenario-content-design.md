# Grilling: demo scenario content design — Payments & Invoicing

Labels: wayfinder:grilling
Status: ready-for-human
Blocked-by: —
Map: ../MAP.md

## Question

Design the scenario's content so every beat lands deterministically. This is the analog of
the okf-demo map's ticket 04 (which engineered Checkout→Billing for Query and a missing
Ledger doc for Lint) — same discipline, new domain.

- **The legacy doc set.** How many `.docx` files, what each covers, and their SVN provenance
  (paths, r-numbers, authors, dates). Enough to look like a real 2019 architecture pack,
  small enough to ingest live.
- **The Java tree.** Package layout, class inventory, which Spring/Kafka pieces appear, and
  how it stays honest at ~15–25 files while looking like a real Payments + Invoicing pair.
- **The engineered drifts.** The headline one is given: legacy doc says synchronous
  `REST /api/v1/invoices`, code publishes `InvoiceRequestedEvent` over Kafka and has no such
  controller. **How many others, and of what kind?** Candidates: a renamed/retyped data-model
  field, a dependency the doc claims that no longer exists, a doc claim that is still
  correct (the control case — Verify must not cry wolf), and something genuinely ambiguous
  (the "cannot tell" case ticket 02 must handle).
- **The re-verify beat.** Which single code edit the walkthrough makes, and which page it
  must flip to `drift_detected`.
- **The Q&A questions.** The 3–4 questions asked at the end, the audit-ready answer each must
  produce, and — for each — the specific wrong answer naive chunk retrieval would give. These
  are the demo's punchline; they are chosen here, not improvised at walkthrough time.

Use /grilling. Blocks the corpus authoring (ticket 06).
