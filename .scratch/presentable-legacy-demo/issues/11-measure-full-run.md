# Task: measure a full 6-document ingest + verify run

Labels: wayfinder:task
Status: needs-info
Blocked-by: 05-author-six-doc-corpus, 07-build-supersession, 08-build-verification-section-v2
Map: ../MAP.md

## Question

Get the number. How long does the full arc actually take, and how many pages does six
documents produce?

### Why this exists as its own ticket

`verify_wiki` makes **one LLM call per concept page** — deliberate, per ADR 0018: a shared
iteration budget across pages would exhaust partway and report "no drift found", a silent
false negative, which is the exact failure the design exists to prevent.

Two documents produce a handful of pages. Six could produce 15–20, each independently
exploring a ~5.8K-token code tree. That is potentially many minutes of dead air, and the
demo is presented live.

**No fix is ticketed, on purpose.** Parallelising the verify loop *and* the REPL's `y/n`
apply gate is a real build with real risk, and it should not be undertaken against a guess.
This ticket produces the number that decides whether anything is needed. The map's fog
records the open question.

### Measure

- Wall-clock for the bulk ingest of the 5 baseline docs.
- Concept page count produced (and how much it varies between runs — page names and counts
  vary by model, as `docs/demo.md` already documents).
- Wall-clock for `verify_wiki` across those pages, and the per-page spread.
- Wall-clock for the single live ingest of doc 6, and for a single targeted
  `verify <page>` — these are the two the audience actually watches.
- Token cost of the whole arc, since the headline path is a frontier model over OpenRouter.

Run it on the frontier model the demo will use, not a local model — the number for a
different model is not the number.

### Then answer

Is any of this a problem? If the pre-demo bulk work is slow but the live beats are fast, the
answer is no and the map's fog patch closes with "measured, fine". Say that plainly if so —
a ticket that measures and finds nothing wrong has done its job.
