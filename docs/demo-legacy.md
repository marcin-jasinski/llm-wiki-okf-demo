# Demo walkthrough — legacy `.docx` design docs vs. real code, on xWiki

> **Status: scripted, not yet live-verified.** Every command below has been checked
> against the actual code (ingest of both `.docx` files completed live against the
> real xWiki instance while drafting this doc), but the full arc — Verify, the
> Q&A answers, and the re-verify beat — has not yet been run end to end. The
> boxed **`[LIVE RUN]`** sections are where the real captured output goes; do not
> fill them in with invented text. Run the script, paste in exactly what comes
> back, then delete this status note.

This is the second flagship demo (the first is [`docs/demo.md`](demo.md), which
stays as the happy-path walkthrough). Where that demo shows Ingest → Query →
Lint, this one shows the fourth Operation, **Verify** ([ADR 0018](adr/0018-verify-operation.md),
[ADR 0019](adr/0019-okf-drift-schema.md)): two 2019 `.docx` design documents for
a fictional **Payments & Invoicing** integration, carrying SVN-style provenance,
are ingested into the wiki — then checked against `demo/code/`, a real buildable
Spring/Maven tree the documented behaviour has quietly drifted away from.

The engineered contrast: the 2019 docs say Payments creates an invoice by
calling `POST /api/v1/invoices` **synchronously** on capture. The code does not
do that — `PaymentService.capture` publishes an `InvoiceRequestedEvent` over
Kafka, consumed asynchronously by `InvoiceRequestedListener`. The REST endpoint
the docs describe still exists in source, in a class marked
`@Deprecated(since = "2.0", forRemoval = true)` with **zero call sites** — a
naive grep for the endpoint string finds it and would conclude the docs are
accurate. Verify does not stop at "found the string"; every finding requires a
second citation proving the thing is actually reachable.

## Prerequisites

Everything [`docs/demo.md`](demo.md) needs, plus:

- **A JDK and Maven**, to compile `demo/code/` — this is a credibility check for
  whoever reviews the demo, not a runtime dependency of the agent (it only
  *reads* the tree; nothing in this walkthrough or the test suite shells out to
  Maven). Verified on Maven 3.9.16 / JDK 25:

  ```
  cd demo/code && mvn -q compile
  ```

- **A frontier model for Verify.** Like the Lint beat in `docs/demo.md`, Verify
  is the beat that most rewards a strong model — it has to explore a real code
  tree, grep for call sites, and decide `confirmed` / `drifted` / `unreachable`
  / `undetermined` without guessing. Point `LLM_BACKEND=openrouter` at a
  tool-capable frontier model (`anthropic/claude-sonnet-4.5` is what this
  walkthrough was drafted against). Small local models are best-effort here —
  expect the same non-convergence `docs/demo.md` documents for Lint.

## Resetting for a fresh run

```
uv run scripts/reset_sources.py      # empties demo/sources/ and demo/wiki/
uv run scripts/reset_xwiki.py        # wipes the WikiDemo space over REST, container untouched
```

`reset_sources.py` deliberately does **not** touch `demo/code/` — the re-verify
beat below edits a tracked file there and needs `git` to undo it, not a reset
script.

## Setup

On top of `docs/demo.md`'s `.env`, add the Evidence Tree Verify reads (ADR 0018,
ADR 0026; always local disk, even when `WIKI_BACKEND=xwiki`). Here it is a
source checkout, so the agent sees `demo/code/` through the `evidence/` root:

```
EVIDENCE_DIR=<repo>/demo/code
```

This walkthrough targets the **xWiki backend** — `WIKI_BACKEND=xwiki` plus the
same `XWIKI_*` block as `docs/demo.md`'s Part 2. Nothing about Verify is
backend-specific; running it on `local` instead works the same way, just
without the xWiki page-history angle in "Verifying the write gate" below.

## Part 1 — ingest the legacy docs

```
cp demo/sources.legacy/*.docx demo/sources/
```

Start `uv run main.py` first if it isn't already running — the watcher picks up
both files on its next poll — or ingest each explicitly from the REPL:

```
> ingest sources/payments-invoicing-integration-design.docx
> ingest sources/payments-oncall-runbook.docx
```

| Doc | Provenance | Role |
|---|---|---|
| `payments-invoicing-integration-design.docx` | `svn://svn.meridian.internal/arch/payments/integration-design.doc@r4821` — J. Kowalski, 2019-03-14 | The architecture claims |
| `payments-oncall-runbook.docx` | `svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc@r5107` — A. Nowak, 2019-11-02 | Operational advice built on those claims — repeats the stale REST claim independently |

**Expected:** each ingest reads the `.docx` (tables and bullet lists convert
faithfully — the endpoint table and the alerts table are the two places this
matters), writes typed concept pages plus a source-summary page, and updates
`index.md` / `log.md`. A capable model tends to split this content into several
fine-grained concept pages rather than one page per source doc (e.g. a page for
invoice creation, one for the REST API surface, one per alert) — exact page
names vary by run; what matters is that every claim below lands *somewhere*
linked from `index.md`.

```
[LIVE RUN] paste the two ingest reports here (or the watcher's auto-ingest
output if dropped in while main.py is already running), and the resulting
page tree.
```

## Part 2 — Verify

```
> verify the wiki
```

This runs one `verify()` call per concept page (ADR 0018 — a shared iteration
budget across pages would silently exhaust and report "no drift found"), each
exploring `evidence/` independently. The five claims engineered into the docs, and
the outcome each must produce:

| # | Documented claim (2019) | Reality in code | Outcome |
|---|---|---|---|
| 1 | "Payments creates an invoice by calling `POST /api/v1/invoices` synchronously on capture." | `PaymentService.capture` publishes `InvoiceRequestedEvent` (`PaymentService.java:59`); consumed by `InvoiceRequestedListener.java:26` | **drifted** |
| 2 | The endpoint `/api/v1/invoices` (design doc's endpoint table) | Present only in `InvoiceRestClient.java:19`, `@Deprecated(since="2.0", forRemoval=true)`, **zero call sites** | **unreachable** |
| 3 | "Invoices can be created over the invoicing REST API." | `InvoiceController` exposes **only GETs** — no POST exists anywhere | **drifted (absence)** |
| 4 | "A capture is refused unless the payment is in AUTHORISED state." | Exactly what `PaymentService.capture` does (`PaymentService.java:47-52`) | **confirmed** — the control claim |
| 5 | "Failed invoice creation is retried three times before alerting." | No retry logic in source; may live in broker/infra config the agent cannot see | **undetermined** |

After the run, the REPL prints one summary line per page plus the findings, then:

```
Apply these findings to the wiki page(s)? [y/n]:
```

Answer `y` (the human-gated apply step, ADR 0018 — the model decided what the
findings *are*, never how they land on the page). Each affected page gains four
frontmatter keys (`status`, `verified_at`, `verified_against`, `source_docs`)
and a `# Verification` section listing each finding with its two citations
(found-at, reachable-from). The superseded claim's own heading gets prefixed
`[DEPRECATED] ` — the original prose is never rewritten or removed, only
labelled, because a retriever surfacing that paragraph undecorated *is* the
demo's contrast (ADR 0019).

```
[LIVE RUN] paste the full verify_wiki output here: per-page summaries, the
findings for each of the five claims above, and the apply confirmation.
```

## Part 3 — Q&A

Ask these three from the REPL. For each, note what a naive chunk retriever
would have surfaced instead — **reasoned, not measured**: no vector-RAG arm was
built for this demo (map scoping decision), so the contrast column below is
argued from how similarity-ranked retrieval works, not from a baseline that was
actually run.

**1. "I'm new here — how does a payment become an invoice?"**
- *Expected wiki answer:* asynchronous — `PaymentService.capture` publishes
  `InvoiceRequestedEvent` (`PaymentService.java:59`), consumed at
  `InvoiceRequestedListener.java:26`. The 2019 REST claim appears under its
  `[DEPRECATED]` heading with the drift finding beside it.
- *Naive chunk retrieval:* the design doc and the runbook both describe
  `POST /api/v1/invoices`. Two independent sources agreeing outranks one correct
  page under similarity scoring, so the wrong answer is delivered confidently.

**2. "Invoicing is down. Can we still take payments?"**
- *Expected wiki answer:* yes — capture only publishes an event; invoicing
  catches up once it recovers.
- *Naive chunk retrieval:* the runbook explicitly describes a synchronous
  dependency ("captures will fail... payments cannot be taken while invoicing
  is unavailable"), so the answer is "no." Wrong, and the most operationally
  dangerous moment in the demo — this is a call someone would act on at 3am.

**3. "Which claims in the payments docs are no longer true, and what is the evidence?"**
- *Expected wiki answer:* enumerates the findings with `file:line` citations
  and the commit verified against (this is the audit-question — it needs the
  pages to have actually been through Verify + apply first).
- *Naive chunk retrieval:* cannot answer this at all — it has no representation
  of a claim's status, only of text similarity.

```
[LIVE RUN] paste the three real answers here.
```

## Part 4 — the re-verify beat

Drop the `AUTHORISED` guard in `PaymentService.capture` — claim 4, the control
case, is the one edit that flips live:

```
# demo/code/payments/src/main/java/com/meridian/payments/service/PaymentService.java:49
# remove the guard so a PENDING payment can be captured
git add demo/code/payments/src/main/java/com/meridian/payments/service/PaymentService.java
git commit -m "demo: drop AUTHORISED guard for the re-verify beat"
```

Then re-run Verify (`> verify the wiki`, or target just the affected page with
`> verify services/payments.md`). `git_head` re-reads `.git/HEAD` at call time,
so the same running REPL picks up the new commit automatically.

**Expected:** claim 4 flips `confirmed → drifted`, and the page's `status`
flips `active → drift_detected` against the new `verified_against` commit — a
green page turning red live, because someone touched the code.

```
[LIVE RUN] paste the before/after verify summaries and the page's frontmatter
diff (status + verified_against) here.
```

Undo the edit afterward — `reset_sources.py` does not touch `demo/code/`:

```
git revert --no-edit HEAD
```

(Or `git reset --hard HEAD^` if the commit was never meant to be kept — check
`git log` first, same caution as anywhere else in this repo.)

## CommonMark table rendering — confirm during the live run

ADR 0019 chose one bullet block per finding over a markdown table because
xWiki's CommonMark table support was unverified at design time. **Open a
verified page in the xWiki UI during this run and check**: if a plain markdown
table renders cleanly there, the Verification section is a candidate for a
cosmetic upgrade from bullets to a table (long citation text may still wrap
badly in cells — judge on the real render, not in the abstract).

```
[LIVE RUN] table support: yes / no, with a note on how it looked.
```

## Verifying the write gate

Same idea as `docs/demo.md`'s conformance check, but the interesting artifact
here is the audit trail: open `http://<xwiki-host>/xwiki/bin/view/WikiDemo/...`
on an affected page and look at its History tab — the pre-verify and
post-verify revisions are both there, exactly as ADR 0013 promises for any
xWiki write.

## Notes for presenting

- No vector-RAG baseline was built (see Part 3) — say so plainly if presenting
  this; the honest framing is the point, not a hedge.
- The JDK/Maven prerequisite is a credibility check a reviewer can act on, not
  a gate the demo depends on.
- Verify is the beat most sensitive to model strength, same caveat as Lint.
