# Task: walkthrough + live end-to-end verification on xWiki

Labels: wayfinder:task
Status: wontfix — **closed unresolved 2026-07-27, superseded, ruled out of scope**
Blocked-by: — (06-author-demo-corpus, 07-build-verify-operation both closed 2026-07-26)
Map: ../MAP.md

> **Superseded.** This ticket was never run. Its whole value is *captured output*, and the
> [Presentable Legacy Demo map](../../presentable-legacy-demo/MAP.md) changes the corpus
> (2 docs → 6), the link handling, and the generated page format — so a run now would
> capture output that map immediately invalidates. Absorbed by
> [ticket 13](../../presentable-legacy-demo/issues/13-live-run-and-walkthrough.md).
>
> **The setup notes and gotchas below remain accurate and are still worth reading** — the
> `CODE_DIR` / `git_head` behaviour, the re-verify beat needing a commit, the Maven
> prerequisites, and the open CommonMark-table question all carry forward unchanged.

## Question

Write `docs/demo-legacy.md` and prove it by running it.

- The scripted arc: ingest the legacy `.docx` pack → Verify against `demo/code/` → drift
  caught and written → published to xWiki → the 3–4 Q&A questions from ticket 04 with their
  real answers → the re-verify beat (edit the code, re-run Verify, page flips to
  `drift_detected` against the new commit).
- **Run it end to end against the live xWiki on a frontier OpenRouter model and paste the
  real output in**, same bar as the okf-demo map's ticket 10. Nothing in the walkthrough is
  aspirational.
- The vector-RAG contrast, in prose, anchored to the actual captured answers: for each Q&A
  question, what a chunk retriever would have surfaced from the 2019 doc and why it could not
  have ranked the code above it. Honest framing — no strawman, and say plainly that no
  baseline was run.
- Note the prerequisites the Meridian demo does not have (JDK/Maven) and the local-model
  caveat for Verify.
- **Confirm during the live run**: whether xWiki's CommonMark renders markdown tables. ADR 0019
  chose bullets for the Verification section because table support there is unverified; if
  tables render cleanly, the findings block is a cosmetic upgrade worth taking.
- README: the new Operation, the second demo, and a link.
- Record any gotcha found during the live run in this ticket, as previous tickets did — those
  notes have been the most reused part of this tracker.

## Ready to run (2026-07-26)

Everything this ticket consumes now exists; only the run itself is outstanding. Deliberately
not started: the whole point is captured output, and a walkthrough written ahead of the run
would be exactly the aspirational document this ticket forbids. Deferred by the user until
xWiki is up — it was not running when tickets 05/06 landed.

Setup for whoever picks this up:

```
CODE_DIR=demo/code           # git_head resolves this to the enclosing repo's HEAD
uv run scripts/reset_sources.py
cp demo/sources.legacy/*.docx demo/sources/     # the watcher ingests both
```

- The re-verify beat edits `demo/code/payments/src/main/java/com/meridian/payments/service/PaymentService.java`
  (drop the `AUTHORISED` guard at line 49) **and needs a commit** — the stamp comes from the
  enclosing repo's HEAD, so an uncommitted edit flips the finding but not `verified_against`.
  Undo with git; `reset_sources.py` deliberately does not touch `demo/code/`.
- README currently says the corpus exists but the walkthrough does not. Restore the
  `docs/demo-legacy.md` link (Try it + Design docs) when writing it.
- JDK/Maven prerequisite: `mvn -q compile` in `demo/code/` is the check, verified on Maven
  3.9.16 / JDK 25. `mvn test` additionally needs the Mockito/Byte Buddy overrides already in
  the poms — mention them if the walkthrough tells anyone to run the tests.
