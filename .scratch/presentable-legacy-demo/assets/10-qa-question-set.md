# Q&A question set — five questions for the six-document corpus

Design asset for [Grilling: the expanded Q&A set](../issues/10-expanded-qa-set.md). Build
spec for [Task: the live end-to-end run](../issues/13-live-run-and-walkthrough.md), which
replaces every "expected answer" below with what the model actually said.

## 0. Two findings before the question set itself

Ticket 10 asked two things to be checked, not assumed, before designing around them:

- **The cross-document pair exists.** Ticket 03's asset
  ([`03-new-docs-claim-set.md`](03-new-docs-claim-set.md)) designed exactly one: claim 7
  (data model — `PaymentStatus.REFUNDED` is unreachable, no refund endpoint or method
  exists) + claim 10 (incident postmortem — a PagerDuty alert `payments-refund-failure-rate`
  pages on-call for refund failures). Confirmed present; question 4 below is built on it.
- **Query did not surface supersession to the model — fixed, not handed back.** `QUERY_PROMPT`
  (`wikiagent/agent.py`) told the model to watch for `status`/`[DEPRECATED]` but said nothing
  about `superseded_by`/`supersedes`/`[SUPERSEDED]` (ADR 0022). A model reading a superseded
  page's raw frontmatter might notice the pointer anyway, but "might notice unprompted" is not
  the same guarantee the `status` field already gets, and question 3 below only has a real
  answer if the model reliably follows it. Since the fix was a same-shaped prompt addition
  (one paragraph, mirroring the existing `[DEPRECATED]` clause) rather than a new capability,
  it is fixed directly in this session rather than handed back to ticket 04 — see
  `wikiagent/agent.py`'s `QUERY_PROMPT` and `tests/test_supersession.py`'s
  `test_query_prompt_surfaces_supersession_to_the_model`.

## Ordering and why it builds

1. Onboarding — sets the scene, and (new) is the first proof the correction actually changes
   the default answer, not just the answer to a question that names it.
2. Invoicing-down — the operational-stakes question; unchanged in shape, sharper in contrast.
3. Supersession, asked directly — names the new capability in isolation before question 4 asks
   the corpus to do something harder with it.
4. The cross-document refund question — the synthesis a chunk retriever cannot do at all.
5. The audit question — the summary that closes the arc: every stale claim, named, with evidence.

Individual correctness → operational stakes → the named mechanism → synthesis → full audit.
Question 2 (per the old map) has earned its place by being the strongest single-doc contrast;
questions 1 and 3 (from the old three) had to re-earn theirs against six documents and both did,
on different grounds — 1 by becoming a stronger test (does the *default* answer change, not just
the answer to a question that says "2024"), 3 by gaining new content to be true about at all.

## 1. Onboarding — "I'm new here — how does a payment become an invoice?"

**Why it survives, changed:** against the 2-doc corpus this only tested whether the model could
summarize the design doc. Against six documents, asked *after* doc 6 is ingested and the
supersession recorded (ticket 13's arc puts Q&A after step 3), it tests something sharper: does a
plain lookup — one that never mentions 2019, 2024, or "correction" — still surface the *current*
architecture, or does it repeat the highest-similarity 2019 prose because that is what the
question superficially matches?

**Expected answer (prediction):** Payments publishes an `InvoiceRequestedEvent` to the
`invoice.requested.v1` Kafka topic on capture; Invoicing consumes it asynchronously and creates
the invoice in its own transaction (idempotently — a duplicate event for an already-invoiced
payment is a no-op, confirmed against `InvoiceService.createFromPayment`). The model should name
the 2019 design doc's synchronous-REST description as superseded by the 2024 correction, not
present the 2019 flow as current.

**Naive-retrieval contrast (reasoned, not measured — no vector-RAG arm was built):** the query
"how does a payment become an invoice" is near-verbatim the 2019 design doc's own section title
("Invoice creation on capture") and shares far more surface vocabulary with it (`POST`,
`/api/v1/invoices`, "synchronously") than with the 2024 correction's Kafka-flavored prose. A
similarity-ranked retriever has every incentive to return the fluent, wrong, on-topic 2019 chunk
and no representation of "superseded" to rank against it.

## 2. Operational stakes — "Invoicing is down. Can we still take payments?"

**Why it survives, sharper:** the 2019 on-call runbook still says, in bold, "Payments cannot be
taken while invoicing is unavailable" — an instruction to stop taking money that direct code
reading already contradicted before this map. It is now *also* explicitly superseded prose (its
architecture premise is the same one the 2024 doc corrects), so the correct answer has two
independent reasons to override it, not one.

**Expected answer (prediction):** Yes. Since the move to the async Kafka flow, a capture no
longer calls the invoicing service synchronously — it publishes an event and returns. Invoicing
being down delays invoice creation, not payment capture. The 2019 runbook's instruction to stop
taking payments describes the pre-2021 architecture and should not be followed as written.

**Naive-retrieval contrast:** "invoicing is down, can we take payments" matches the runbook's
own section heading ("Invoicing is unavailable") and its bolded sentence almost verbatim — the
single most retrievable, most wrong chunk in the whole corpus. No naive retriever has a signal
to prefer the correction over this near-perfect lexical match.

## 3. Supersession, named directly — "Is the 2019 integration design still accurate?"

**Why it is new:** this is the one question that only has an answer because ADR 0022 exists at
all — chunk retrieval over the 2019 doc alone returns "yes, here is what it says," because a
chunk has no representation of its own staleness.

**Expected answer (prediction):** No, on the "Invoice creation on capture" section specifically —
it is marked `[SUPERSEDED]` and its frontmatter points (`superseded_by`) at the 2024 correction,
which the model should name and summarize. Everything else in the 2019 doc not touched by the
correction (capture preconditions, the REST endpoint list for existing reads) is unaffected by
this specific correction, though claim 8 (the 400-vs-422 status code) is separately `drifted`
per Verify, on different grounds (code contradiction, not human correction) — a good moment for
the answer to distinguish "corrected by a human" from "found drifted by Verify," since both are
true of this small document and they are independent facts (ADR 0022).

**Naive-retrieval contrast:** a similarity search for "is X still accurate" has no chunk that
directly answers a self-referential question about a document's own validity — at best it
returns the document's own confident prose, which reads as "yes" by omission.

## 4. The cross-document question — "What happens when a refund fails, and who gets paged?"

**Why this pair:** ticket 03's design, verbatim — claim 7 (data model: `PaymentStatus.REFUNDED`
exists but is unreachable, no refund endpoint or method anywhere in `PaymentService`) and claim
10 (incident postmortem: alert `payments-refund-failure-rate` pages on-call when refund attempts
fail more than 3 times in 5 minutes). Neither claim alone is the interesting fact.

**Expected answer (prediction):** Structurally, refund failures cannot happen, because refunds
cannot happen at all — there is no refund endpoint on `PaymentController` and no refund method
anywhere in `PaymentService`; `PaymentStatus.REFUNDED` is a documented, unreachable status. The
alert `payments-refund-failure-rate` is real and would page on-call under its stated condition,
but it monitors a code path that does not exist, so (undetermined from `code/` alone) it can
structurally never fire. The model should flag this as worth escalating rather than asserting a
confident number for how often it pages — claim 10 is `undetermined` for a reason.

**Naive-retrieval contrast:** this is exactly the case similarity-ranked retrieval is worst at.
"Refund fails... paged" lexically matches the postmortem's alert-table row far better than it
matches the data model doc's unreachable-enum sentence, which does not mention refund *failure*
at all, only that the status exists and nothing sets it. A top-k chunk retriever most likely
returns only the alert row, and the honest, confidently wrong answer is "on-call gets paged when
refunds fail more than 3 times in 5 minutes" — true of the alert's *configuration*, silent on the
fact that it is unfalsifiable in production.

## 5. The audit question — "Which claims in the payments docs are no longer true, and what is the evidence?"

**Why it survives:** still the one question chunk retrieval cannot answer at all — a claim's
truth status is not a property any chunk carries. Against six documents it now has a real answer
with breadth: two independent kinds of "no longer true" (Verify's code-contradiction and ADR
0022's human correction), which the model should distinguish rather than flatten into one list.

**Expected answer (prediction), by kind:**
- **Verify-drifted / unreachable** (evidence: code, cited `path:line`): claim 1 (invoice
  creation is sync REST — drifted, also separately superseded), claim 8 (capture-rejection
  returns 400 — actually 422, drifted), claim 9 (dead-letter handling exists — no error handler
  or DLQ configured, drifted), claim 7 (refunds work — `REFUNDED` unreachable).
- **undetermined** (Verify could not establish either way from `code/`): claim 10 (the PagerDuty
  refund alert — an external monitoring-config fact, not in the Java tree).
- **Superseded by a human correction, independent of Verify** (evidence: the 2024 doc):
  claim 1's "Invoice creation" section specifically, now also carrying `[SUPERSEDED]` and
  `superseded_by`.
- **Confirmed, cited as a control** (evidence the tool does not cry wolf): claim 6 (invoice
  creation is idempotent — confirmed against `InvoiceService.createFromPayment`), and whichever
  of claims 2–5 Verify still confirms against the current tree.

**Naive-retrieval contrast:** unchanged in kind from the old map, restated for six documents —
a retriever has no query-independent signal for "which of these claims are stale"; it can only
return whichever chunk best matches the literal words in the question, and no chunk's content is
"I am no longer true."
