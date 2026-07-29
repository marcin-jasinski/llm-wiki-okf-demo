# Task: the live end-to-end run + rewrite docs/demo-legacy.md

Labels: wayfinder:task
Status: needs-info
Blocked-by: 02, 05, 07, 08, 09, 10, 11, 12, 14
Map: ../MAP.md

## Question

Run the whole demo end to end against the live xWiki on a frontier model, and rewrite
[`docs/demo-legacy.md`](../../../docs/demo-legacy.md) around what actually came back.

**This ticket absorbs [ticket 08 of the `legacy-code-alignment` map](../legacy-code-alignment/issues/08-walkthrough-and-live-verification.md)**,
which was ruled out of scope there rather than resolved — its live run would have captured
output against the 2-document corpus and the broken links this map replaced. Read it anyway:
its setup notes and gotchas are still accurate, and it is where the CommonMark-table question
and the `git_head` behaviour were first written down.

### The arc to run and capture

1. **Pre-demo state** — ticket 09's setup script brings up the 5 baseline docs. **Decide the
   default here**: baseline docs ingested but unverified (Verify runs live on them), or
   ingested and verified green (only the live doc's drift stands out). This is the map's open
   staging question and this ticket owns it. Whichever you pick, ticket 09's flag must
   produce it.
2. **Live ingest of doc 6** — the 2024 markdown correction. The one document the model has
   never seen, ingested in front of people.
3. **Supersession** — the 2019 claim recorded as superseded by the 2024 doc (ticket 04/07).
4. **Verify** — findings with embedded code excerpts (ticket 06/08), citations proving
   reachability, `index.md` badges reflecting real page status.
5. **Q&A** — ticket 10's question set, asked for real.
6. **The re-verify beat** — drop the `AUTHORISED` guard in `PaymentService.capture`
   (`demo/code/payments/src/main/java/com/meridian/payments/service/PaymentService.java:49`)
   **and commit it** — the stamp comes from the enclosing repo's HEAD, so an uncommitted edit
   flips the finding but not `verified_against`. Watch a page, and ideally its catalog badge,
   flip green → red. Undo with git afterwards; `reset_sources.py` does not touch
   `demo/code/`.

### The bar

**Nothing in the walkthrough is aspirational.** Paste in exactly what came back. The current
`docs/demo-legacy.md` is stamped "scripted, not yet live-verified" with empty `[LIVE RUN]`
blocks — that stamp comes off only when every block holds real output. If a beat did not
work, that is a finding to hand back to its ticket, not something to write around.

### Also

- The vector-RAG contrast in prose, anchored to the **actual captured answers** — honest
  framing, no strawman, and say plainly that no baseline was run (map scoping decision, both
  maps).
- Prerequisites Meridian does not have: JDK/Maven for `mvn -q compile` in `demo/code/`
  (verified on Maven 3.9.16 / JDK 25; `mvn test` additionally needs the Mockito and
  Byte Buddy version overrides already in the poms). Plus the frontier-model caveat — Verify
  is the beat most sensitive to model strength, same as Lint.
- **README**: the second demo, the new capability from ticket 07, and a restored
  `docs/demo-legacy.md` link in both the Try-it and Design-docs sections.
- Record every gotcha found during the run in this ticket. Across both maps those notes have
  been the most reused thing in the tracker.
