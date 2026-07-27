# New-docs claim set — three 2019 documents, mined from the existing code tree

Design asset for [Grilling: what the 3 new 2019 docs claim](../issues/03-claim-set-new-legacy-docs.md).
Build spec for [Task: author the 6-document corpus](../issues/05-author-six-doc-corpus.md), in the
same style as the old map's
[`04-scenario-content-design.md`](../../legacy-code-alignment/assets/04-scenario-content-design.md).
No new Java (map charting decision) — every claim below is mined from `demo/code/` as it stands.

## Principle

The existing 2-doc corpus already engineers all four Verify outcomes once each, plus a control.
These three new documents are not three more of the same: three distinct genres (spec, contract,
incident narrative), doubling the claim count from surface the first pair never touched, and
adding one genuine cross-document synthesis the first pair had no room for.

## The three documents

| # | File | Role | Provenance |
|---|---|---|---|
| 3 | `payments-invoicing-data-model.docx` | Data model reference — `Payment`/`Invoice`/`InvoiceLine`/`PaymentStatus` fields, relationships, lifecycle | `svn://svn.meridian.internal/arch/payments/data-model.doc@r4821` — J. Kowalski, 2019-03-14 (matches doc 1) |
| 4 | `payments-api-integration-contract.docx` | API/integration contract — `PaymentController`'s real endpoints and error semantics | `svn://svn.meridian.internal/arch/payments/integration-design.doc@r4821` — J. Kowalski, 2019-03-14 (matches doc 1) |
| 5 | `payments-incident-postmortem-2019.docx` | Incident postmortem — a 2019 Kafka reliability incident and its claimed remediation, plus the resulting alert | `svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc@r5107` — A. Nowak, 2019-11-02 (matches doc 2) |

Provenance deliberately matches the existing pair's authors/vintage rather than spreading
2018–2021 — the "keep 2, add 3" shape stays the corpus's whole personality; spreading vintage
was the variant already ruled out when that shape was chosen.

## Claim → outcome map

| # | Doc | Documented claim (2019) | Reality in code | Outcome |
|---|---|---|---|---|
| 6 | Data model reference | "An invoice is created at most once per payment: a duplicate `InvoiceRequestedEvent` for an already-invoiced payment is a no-op." | `InvoiceService.createFromPayment` checks `findByPaymentId` first and returns the existing invoice if present (`invoicing/src/main/java/com/meridian/invoicing/service/InvoiceService.java:24-27`) | **confirmed** |
| 7 | Data model reference | "A captured payment can be refunded, transitioning it to `REFUNDED` status." | `PaymentStatus.REFUNDED` exists (`payments/src/main/java/com/meridian/payments/domain/PaymentStatus.java:8`) but nothing sets it — no refund endpoint on `PaymentController`, no refund method anywhere in `PaymentService` | **unreachable** |
| 8 | API/integration contract | "A capture attempted on a payment that is not `AUTHORISED` returns `HTTP 400 Bad Request`." | Returns `422 Unprocessable Entity` (`payments/src/main/java/com/meridian/payments/web/PaymentController.java:54`) | **drifted** |
| 9 | Incident postmortem | "Following the incident, invoicing messages that fail deserialization are now routed to a dead-letter topic instead of being dropped." | `KafkaConsumerConfig` configures no error handler or DLQ of any kind (`invoicing/src/main/java/com/meridian/invoicing/config/KafkaConsumerConfig.java`, whole file — no `CommonErrorHandler`/DLQ bean present) | **drifted (absence)** |
| 10 | Incident postmortem | "PagerDuty alert `payments-refund-failure-rate` pages on-call when refund attempts fail more than 3 times in 5 minutes." | Not established either way from `demo/code/` — this is an external monitoring-config claim; nothing in the Java tree confirms or denies a PagerDuty rule | **undetermined** |

Claims 6–10 join the existing five (claims 1–5, unchanged) for **ten claims across six documents**,
still all four outcomes represented, still legible: each new doc contributes to a different genre
so the audience is not shown the same shape of drift twice in a row.

## The cross-document pair (for ticket 10)

**Claim 7** (Data model: refunds are `unreachable` — the capability was never built) and
**claim 10** (Incident postmortem: an alert pages on-call for refund failures) are designed to be
read together. Neither alone tells the real story:

- Claim 10 alone reads as a normal alerting fact — a naive chunk retriever surfaces it as-is.
- Claim 7 alone reads as an unused enum value — mildly interesting, easy to skip past.
- **Combined**: the alert monitors a code path that does not exist. `payments-refund-failure-rate`
  can structurally never fire, because nothing in the system ever attempts a refund. This is the
  kind of synthesis similarity-ranked retrieval is worst at — the two chunks share almost no
  lexical overlap beyond the word "refund," so a retriever has no signal to fetch both together.

Ticket 10's cross-document question should be shaped around this pair, e.g. *"What happens when
a refund fails, and who gets paged?"* — the honest answer names both facts and their collision.

## Collision check with ticket 04 (supersession)

None of claims 6–10 touch claim 1 (the invoicing/Kafka claim [ADR 0022](../../../docs/adr/0022-explicit-supersession.md)'s
2024 doc corrects) or overlap its topic. Ticket 04 already decided the 2024 doc's only job is
correcting claim 1 — no collision, nothing here needs its own supersession treatment.

## Deliverable status

This asset is the build spec ticket 05 authors from. `file:line` citations above are what ticket
06's embedded excerpts will slice once that ticket lands.
