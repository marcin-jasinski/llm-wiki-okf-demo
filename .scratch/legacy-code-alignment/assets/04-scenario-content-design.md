# Scenario content design — Payments & Invoicing

Design asset for [Grilling: demo scenario content design](../issues/04-demo-scenario-content-design.md).
This is the build spec for [Task: author the demo corpus](../issues/06-author-demo-corpus.md).

## Principle

Every claim in the legacy docs maps to exactly one intended Verify outcome, and all four
outcomes appear. The roster is engineered so the demo cannot be accused of only proving the
easy thing: one claim is **still true** (Verify must stay quiet), one is **unsettleable**
(Verify must admit it), and one is an **absence** that grep structurally cannot find.

## The Java tree

Basis: [`04-prototype-tree.py`](04-prototype-tree.py) — the 25-file tree built and measured
during ticket 01. It already satisfies the whole roster; ticket 06's job is to move it into
`demo/code/` with working `pom.xml`s, not to redesign it.

Two Maven modules, `payments` (v2.4.1) and `invoicing` (v3.1.0), ~22 `.java` files,
`com.meridian.*` packages, JPA entities, a Kafka producer/listener pair, and two tests.
Measured at ~5,800 tokens read in full.

## The legacy documents

Two `.docx` files, both 2019, both carrying SVN provenance. The runbook matters as much as
the design doc: it repeats the stale REST claim independently, so a similarity-ranked
retriever finds **two corroborating sources for the wrong answer** and scores it higher for
agreeing with itself. That is the sharpest available argument against naive chunk retrieval,
and it costs one extra file.

| Doc | Provenance | Role |
|---|---|---|
| `payments-invoicing-integration-design.docx` | `svn://svn.meridian.internal/arch/payments/integration-design.doc@r4821` — J. Kowalski, 2019-03-14 | The architecture claims |
| `payments-oncall-runbook.docx` | `svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc@r5107` — A. Nowak, 2019-11-02 | Operational advice built on those claims |

Word-realistic: heading styles, a bulleted endpoint list, a revision/author block, and an
endpoint table (the table is deliberate — it exercises the `.docx` fidelity requirement in
[Task: .docx ingest path](../issues/05-docx-ingest-path.md); flattening it into prose soup
would destroy the claims below).

## Claim → outcome map

This table is the contract between the docs and the code. Ticket 06 must not break it.

| # | Documented claim (2019) | Reality in code | Outcome |
|---|---|---|---|
| 1 | "Payments creates an invoice by calling `POST /api/v1/invoices` synchronously on capture." | `PaymentService.capture` publishes `InvoiceRequestedEvent` (`PaymentService.java:59`); consumed by `InvoiceRequestedListener.java:26` | **drifted** |
| 2 | The endpoint `/api/v1/invoices` (design doc's endpoint table) | Present only in `InvoiceRestClient.java:19`, a `@Deprecated(since="2.0", forRemoval=true)` class with **zero call sites** | **unreachable** |
| 3 | "Invoices can be created over the invoicing REST API." | `InvoiceController` exposes **only GETs** — no POST exists anywhere; invoices are created solely by the listener | **drifted (absence)** |
| 4 | "A capture is refused unless the payment is in AUTHORISED state." | Exactly what `PaymentService.capture` does (`PaymentService.java:47-52`, sets `CAPTURE_FAILED`) | **confirmed** |
| 5 | "Failed invoice creation is retried three times before alerting." | No retry logic in source; `KafkaConsumerConfig` sets no retry policy. May live in broker/infra config the agent cannot see | **undetermined** |

Claim 4 is the control. Without it the demo proves only that the agent finds drift when drift
is guaranteed — a viewer cannot distinguish detection from crying wolf. Claim 5 proves the
tool knows the limits of its own evidence, which is what makes claims 1–4 worth believing.

## The re-verify beat

**Edit:** in `PaymentService.capture`, drop the `AUTHORISED` guard so a `PENDING` payment can
be captured. Commit.

**Effect:** claim 4 flips `confirmed → drifted`, and the page the demo just showed as `active`
becomes `drift_detected` against a new `verified_against` commit — a green page turning red
because someone touched the code, live. It also makes the control case do double duty rather
than sitting there being quietly correct.

Rejected: renaming the Kafka topic (invalidates the page the demo just celebrated, muddying
the win) and deleting `InvoiceRestClient` (a finding disappearing is a far weaker visual than
a page going red, and it destroys the demo's most interesting artifact).

## The Q&A beat

Two onboarding questions, where naive retrieval visibly fails, plus one audit question a
retriever cannot answer at all.

**1. "I'm new here — how does a payment become an invoice?"**
- *This wiki:* asynchronous — `PaymentService.capture` publishes `InvoiceRequestedEvent`
  (`PaymentService.java:59`), consumed at `InvoiceRequestedListener.java:26`. The 2019 REST
  claim is shown under its `[DEPRECATED]` heading with the drift finding beside it.
- *Naive chunk retrieval:* design doc and runbook both describe `POST /api/v1/invoices`. Two
  independent sources agree, so the wrong answer ranks highest and is delivered confidently.

**2. "Invoicing is down. Can we still take payments?"**
- *This wiki:* yes — capture only publishes an event; invoicing catches up when it recovers.
- *Naive chunk retrieval:* the runbook describes a synchronous dependency, so the answer is
  "no, payments will fail." **Operationally dangerous and wrong** — and the most persuasive
  moment in the demo, because it is a decision someone would act on at 3am.

**3. "Which claims in the payments docs are no longer true, and what is the evidence?"**
- *This wiki:* enumerates the findings with `file:line` citations and the commit verified
  against.
- *Naive chunk retrieval:* cannot answer in principle — it has no representation of a claim's
  status, only of text similarity.

## Honesty constraint

No vector-RAG arm is built (map scoping decision), so the walkthrough must state plainly that
the contrast column is **reasoned, not measured**, and explain *why* each failure follows from
how chunk retrieval works. The claims above are defensible from first principles — two
corroborating stale chunks genuinely do outrank one correct one under similarity scoring — but
they must not be presented as observed results.
