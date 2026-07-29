# Grilling: demo scenario content design — Payments & Invoicing

Labels: wayfinder:grilling
Status: closed (2026-07-26)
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
  **Keep the deprecated-but-still-present legacy REST client** — measured in
  [Research: Java code exploration tool surface](01-code-exploration-tool-surface.md) as the
  sharpest trap available: a naive chunk retriever *and* a naive grep both conclude "the
  documentation is accurate" from the same artifact, for the same reason. That is the demo's
  thesis compressed into one file, and it makes the drift finding stronger than a plain
  absence would.
- **The re-verify beat.** Which single code edit the walkthrough makes, and which page it
  must flip to `drift_detected`.
- **The Q&A questions.** The 3–4 questions asked at the end, the audit-ready answer each must
  produce, and — for each — the specific wrong answer naive chunk retrieval would give. These
  are the demo's punchline; they are chosen here, not improvised at walkthrough time.

Use /grilling. Blocks the corpus authoring (ticket 06).

## Comments

**Resolution (2026-07-26)** — full build spec:
[assets/04-scenario-content-design.md](../assets/04-scenario-content-design.md), with the
measured prototype tree preserved as
[assets/04-prototype-tree.py](../assets/04-prototype-tree.py).

- **The Java tree is ticket 01's prototype**, not a fresh design — it already satisfies the
  whole drift roster. Ticket 06 moves it into `demo/code/` with working `pom.xml`s rather than
  redesigning it. 25 files, two Maven modules, ~5,800 tokens read in full.
- **Two legacy `.docx` files**: an integration design and an on-call runbook, both 2019, both
  SVN-stamped. The runbook independently repeats the stale REST claim — so a similarity-ranked
  retriever finds **two corroborating sources for the wrong answer** and ranks it higher for
  agreeing with itself. Cheapest possible strengthening of the anti-RAG argument.
- **Five claims, mapping to all four outcomes**: the headline REST→Kafka drift, the unreachable
  deprecated client, an absence (no POST endpoint exists at all — what grep structurally cannot
  find), a **control claim that is still true** (capture fails closed), and an **undetermined**
  one (retry policy is not in source at all). The control and undetermined cases are what
  separate a detector from a tool that cries wolf.
- **Re-verify beat**: drop the `AUTHORISED` guard in `PaymentService.capture`, commit. The
  control claim flips `confirmed → drifted` and the page goes `active → drift_detected` live —
  a green page turning red because someone touched the code.
- **Q&A**: two onboarding questions plus one audit question. The strongest is *"Invoicing is
  down, can we still take payments?"* — the runbook's stale synchronous claim yields "no,
  payments fail", which is both wrong and operationally dangerous, and it is a decision someone
  would act on at 3am.
- **Honesty constraint recorded**: with no RAG arm built, the contrast column is *reasoned, not
  measured*, and the walkthrough must say so and explain why each failure follows from how
  chunk retrieval works.
