# Grilling: the expanded Q&A set

Labels: wayfinder:grilling
Status: closed (2026-07-27)
Blocked-by: 05-author-six-doc-corpus
Map: ../MAP.md

## Question

Design the Q&A questions the demo asks on stage. Three were sized for two documents; six
documents support more, and support *different kinds*.

The existing three (from [`docs/demo-legacy.md`](../../../docs/demo-legacy.md) Part 3):

1. *"I'm new here — how does a payment become an invoice?"* — the onboarding question.
2. *"Invoicing is down. Can we still take payments?"* — the one where the wrong answer is
   operationally dangerous, and the strongest of the three.
3. *"Which claims in the payments docs are no longer true, and what is the evidence?"* — the
   audit question chunk retrieval cannot answer at all, because it has no representation of a
   claim's status.

### What to settle

1. **How many, and which survive?** More questions is more stage time for diminishing
   returns. Name a target and cut accordingly — question 2 has earned its place, question 1
   and 3 should have to re-earn theirs against the new corpus.
2. **The cross-document question.** Explicitly wanted: one question answerable *only* by
   combining two sources, which is exactly what similarity-ranked chunk retrieval is worst
   at — each chunk individually looks less relevant than a single chunk that answers
   confidently and wrongly. Ticket 03 was asked to design a claim pair supporting this; check
   what it actually produced, and if the pair does not exist, say so rather than inventing a
   question the corpus cannot answer.
3. **A question about supersession.** The 2024 doc is the map's new beat. Something like
   *"is the 2019 integration design still accurate?"* should now get an answer that names
   the superseding document — but only if ticket 04's design actually surfaces that to Query.
   If it does not, that is a finding worth handing back to ticket 04 before ticket 13 runs.
4. **The naive-retrieval contrast for each.** ADR-honest framing, unchanged from the old
   map's scoping decision: **no vector-RAG arm was built**, so the contrast is *reasoned from
   how similarity ranking works, not measured*. Every new question needs its contrast written
   the same way, and the walkthrough must keep saying plainly that no baseline was run.
5. **Ordering.** These are asked live, in sequence. Which order builds?

### Deliverable

The question set with expected answers and per-question contrast, ready for ticket 13 to ask
for real and paste the actual output against. Expected answers written here are *predictions*
— ticket 13 replaces them with what the model really said, including where it differed.
