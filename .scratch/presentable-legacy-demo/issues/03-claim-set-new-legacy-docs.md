# Grilling: what the 3 new 2019 docs claim

Labels: wayfinder:grilling
Status: closed (2026-07-27)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

Design the claim set for three new 2019 `.docx` documents, mined from the **existing** code
tree. No new Java (map charting decision).

The current corpus is two docs carrying five engineered claims, one per Verify outcome plus
a control and an `undetermined` — see [the old map's ticket
04](../legacy-code-alignment/issues/04-demo-scenario-content-design.md) and its
[build spec asset](../legacy-code-alignment/assets/04-scenario-content-design.md). Those five
stay. This ticket designs what the next three documents assert.

### Raw material

`demo/code/` — 22 Java files, 745 lines, two Maven modules. Surface the existing two docs do
**not** touch:

- the data model — `Invoice`, `InvoiceLine`, `Payment`, `PaymentStatus`
- Kafka wiring — `KafkaProducerConfig`, `KafkaConsumerConfig`, `InvoiceEventPublisher`,
  topic names, serialisation
- `InvoiceController`'s real API surface (GETs only) and `PaymentController`
- `InvoiceRepository` / `PaymentRepository` persistence
- the two test files, which document intended behaviour a doc could contradict

### What to settle

1. **Three documents of what kind?** The existing pair is a design doc plus a runbook that
   independently repeats the stale claim — the corroboration is the point. What roles do the
   next three play so the corpus reads as a real accreted pack rather than three more of the
   same? (Data model spec? Integration/interface contract? Incident postmortem? Ops
   procedure?)
2. **Which claims, and which outcome does each engineer?** Every one of `confirmed`,
   `drifted`, `unreachable`, `undetermined` should still be represented across the whole
   corpus, and adding docs is a chance to make the mix less schematic — but the audience must
   be able to follow which pages went red and why. More claims is not automatically better;
   name a target count and defend it.
3. **Does any new claim cross-reference another document?** The map has ticket 10 wanting a
   Q&A question answerable only by combining two sources. That question needs a claim pair
   designed for it here, or it cannot exist later.
4. **Provenance spread.** The user chose "keep 2, add 3" over the variant that deliberately
   spread authors and dates across 2018–2021. Confirm whether the three new docs share the
   existing two's authors/vintage or spread anyway — it is authoring cost only, no code.
5. **Does anything here collide with ticket 04's supersession design?** The 2024 doc corrects
   the invoicing claim. If a new 2019 doc also touches that claim, decide now whether it gets
   superseded too or is deliberately left alone.

### Deliverable

A build spec asset under `assets/`, in the same style as the old map's
`04-scenario-content-design.md` — precise enough that ticket 05 authors from it without
re-deciding anything. Include the `file:line` evidence for each claim, as that asset did;
those citations are what ticket 06's embedded excerpts will slice.

## Comments

### Resolution (2026-07-27)

Build spec: [`assets/03-new-docs-claim-set.md`](../assets/03-new-docs-claim-set.md). Summary:

1. **Three roles**: a data model reference, an API/integration contract, and an incident
   postmortem — distinct genres, not three more design docs.
2. **Five new claims** (claims 6–10), mined from real unmined surface: `PaymentStatus.REFUNDED`
   is declared but never set (**unreachable**); `PaymentController.capture` returns `422` not
   the documented `400` (**drifted**); `KafkaConsumerConfig` has no dead-letter handling despite
   a claimed post-incident fix (**drifted, absence**); `InvoiceService.createFromPayment` is
   idempotent as documented (**confirmed**); a claimed PagerDuty refund-failure alert is
   **undetermined** — outside what the Java tree can confirm or deny. Total corpus: 10 claims
   across 6 documents, every outcome still represented.
3. **Cross-document pair for ticket 10**: claim 7 (refunds are unreachable — never built) +
   claim 10 (an alert pages on-call for refund failures). Read together: the alert monitors a
   code path that doesn't exist. Neither claim alone tells that story, and the two share almost
   no lexical overlap, so naive chunk retrieval has no signal to fetch them together.
4. **Provenance**: matches the existing pair's authors/vintage (J. Kowalski 2019-03-14 ×2,
   A. Nowak 2019-11-02) rather than spreading 2018–2021 — spreading was the variant already
   ruled out when "keep 2, add 3" was chosen over it.
5. **No collision with ticket 04** — none of claims 6–10 touch claim 1, the only claim the 2024
   doc corrects.
