# Grilling: `log.md` claims writes that never happened

Labels: wayfinder:grilling
Status: closed (2026-07-27)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

Should the wiki's history be **narrated by the model** or **derived from the writes that
actually occurred**?

Surfaced by [ticket 01](01-diagnose-broken-cross-links.md), which needed the log as evidence
and found it unreliable. Live `WikiDemo` right now:

```
[2026-07-26 20:50:40] - Creation: added sources/…-design-doc.md,
    services/payments-invoicing-integration.md, services/invoicing-api.md,
    services/payment-states.md
[2026-07-26 21:06:36] - Creation: sources/…-design.md, services/payments-service.md,
    services/invoicing-service.md, concepts/payment-states.md
```

Four entries name **seven** distinct concept pages as created. **Three** exist.
`services/payments-invoicing-integration.md`, `services/payments-service.md`,
`services/invoicing-service.md`, `concepts/payment-states.md` were never written.

`append_log` is deterministic about *formatting and placement* only — the message text is
model-supplied (`primitives.py:108`). So the log records what the model **said** it did.

### Why this is in scope for a presentation-grade demo

This map's destination is a wiki an audience can trust at a glance — `index.md` as a trust
dashboard, explicit supersession, real code beside every finding. `log.md` is on that same
stage, it is OKF's append-only history (spec §7), and it is currently the one page in the
wiki that is *provably wrong*. A demo arguing "audit-ready, unlike naive retrieval" does not
want a visible audit trail that fabricates.

Note this is **not** the same bug as `6b34456`'s `required_tool` fix. That lowered how often
the model narrates without acting. It did not make the log derived — a model that writes 3
pages and reports 4 still produces a false entry.

### To settle

1. **Derived, model-supplied, or both?** The obvious fix — have `append_log` append the paths
   the Operation actually wrote, from the primitives' own record — costs the model's prose
   summary, which is the part that reads well. A hybrid (model's sentence + a deterministic
   `wrote:` line) keeps both and is the likely answer, but decide it rather than assume it.
2. **Where does the truth come from?** `Primitives` is the only thing that knows; it would
   need to accumulate writes per Operation. Check whether the Verify apply step
   (`apply_pending_records`) and `ensure_index_entries` — which also write — should appear in
   the log at all, or only Ingest.
3. **Does OKF §7 constrain the entry shape?** It specifies append-only; check whether it says
   anything about content, and record the reading.
4. **What happens to the four false entries already live?** Same question as the dangling
   catalog link in [ticket 02](02-clickable-cross-links-both-backends.md) — rewriting history
   fights append-only. Likely deferred to [ticket 05](05-author-six-doc-corpus.md), which
   re-authors the corpus from scratch anyway; confirm that clears it.
5. **Is this worth building at all?** A legitimate outcome is "no — ticket 05 wipes the wiki,
   the fixed loop makes it rarer, and no one reads `log.md` on stage." Say so explicitly and
   close it rather than leaving it half-decided.

### Deliverable

A decision. If it is "build", a written design small enough to fold into an existing build
ticket rather than spawning its own.

## Comments

### Resolution (2026-07-27)

**Decision: build, hybrid.** OKF §7 checked and confirmed to impose no constraint here — log
entries are prose, "the leading bold word is a convention, not a requirement" — so this is a
local trust decision, not a spec question (clears the ticket's question 3).

1. **Hybrid, not fully derived.** The model still supplies its prose sentence; `append_log`
   additionally appends a mechanical `wrote: path1, path2, ...` line sourced from a new
   `Primitives` write accumulator — never from what the model claims. Keeps the log readable
   while making a repeat of ticket 01's four-claimed/three-written gap visible in `log.md`
   itself.
2. **Backstop writes get logged too.** `ensure_index_entries`'s additions and
   `apply_pending_records`'s Verify-apply writes get the same deterministic `append_log` call,
   using their own existing summary strings — no model sentence needed since they're already
   mechanical. `refresh_stored_links`'s sweep stays unlogged (round-trip repair, not new
   content, already reports dangling links inline).
3. **The four already-live false entries need no repair** — ticket 09's setup script wipes the
   xWiki space before every re-ingest, and ticket 05 re-authors the corpus from scratch. They
   disappear on the next setup run.
4. **Folded into [ticket 08](08-build-verification-section-v2.md)** (now blocked on this
   ticket too) rather than spawning its own — 08 already touches `ensure_index_entries` and
   the apply-step machinery this needs. **[Ticket 07](07-build-supersession.md)** gets a small
   follow-on to wire its own apply step through the same mechanism once 08 lands it.
