# Grilling: explicit supersession — schema, owner, and the 2024 correction doc

Labels: wayfinder:grilling
Status: closed (2026-07-27)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

Design how the wiki records that a 2024 document supersedes a 2019 claim.

**This is the highest-risk ticket on the map** — the only genuinely new agent capability
here. Everything else is content, a bug fix, or presentation.

The user was offered "let the code adjudicate — both claims sit on the page, Verify picks a
winner against the same commit, zero agent changes" and **rejected it as too subtle on
stage**. Supersession must be explicit and visible.

### What to settle

1. **Schema.** `supersedes` / `superseded_by` frontmatter? Both directions, or one with the
   other derived? Hard constraint from ADR 0019: **frontmatter must stay flat** —
   `clean_frontmatter` mangles nested mappings. A supersession that wants to carry
   (which claim, by which doc, on what date) is naturally a nested record, so this is a real
   design problem, not a naming exercise.
2. **Page-level or claim-level?** ADR 0019 already marks individual *headings* with a
   `[DEPRECATED] ` prefix while leaving the prose verbatim. Does supersession attach to the
   page, or to the same heading granularity? Consistency with that existing mechanism matters
   more than elegance.
3. **Which Operation owns it?** Ingest is the one reading the new doc and the one that can
   already update existing pages. Verify is the one that already writes status frontmatter
   but is **read-only by design** (ADR 0018 — no `write_file`, findings land through a
   deterministic human-gated step). A fifth Operation is almost certainly wrong. Note the
   split this repo keeps returning to: *the model decides what, deterministic code decides
   how it lands* — `okf.apply_findings`, `ensure_index_entries`, the REPL `y/n` gate. Whatever
   owns supersession should follow it.
4. **Collision with ADR 0019's status rules.** That ADR is explicit: `status` is worst-wins
   over `active` / `drift_detected` / `unverified`, and **Verify never sets `deprecated` —
   that stays human.** Is `superseded` a fourth `status` value, or an orthogonal key? A
   fourth value has to answer what worst-wins means when a superseded page is also drifted.
   An orthogonal key has to answer what a reader does when the two disagree.
5. **Detection.** How does the agent know the 2024 doc supersedes anything? Model judgment on
   ingest (reads `index.md`, sees the conflicting page) is the natural fit and matches the
   existing prompt flow — but it is a judgment call the model will sometimes flub, and this
   one has to work *live, on stage, once*. What is the fallback when it misses? Is there a
   deterministic backstop, or does the human confirm it through the existing ingest gate?
6. **Provenance for a git-era doc.** In the map's fog: the 2019 docs carry `svn://…@rNNNN`.
   Does the 2024 doc carry a commit SHA and repo URL, and is that a new frontmatter shape, a
   free-text line, or just `source_docs`? This may resolve here — if it does, clear it from
   the map's fog.
7. **What the 2024 doc actually says.** Enough content design to hand ticket 05 a
   specification: which claims it corrects, how explicitly, and whether it also introduces
   anything new that Verify must confirm green.

### Deliverable

An ADR (next free number **0021** — coordinate with ticket 02, which also wants one; whoever
lands second takes 0022), new vocabulary in `CONTEXT.md` if the term is new, and a written
spec for ticket 07 to build and ticket 05 to author against.

## Comments

### Resolution (2026-07-27)

Ticket 02 took 0021 first; this landed as **[ADR 0022](../../../docs/adr/0022-explicit-supersession.md)**,
new **Supersession** vocabulary added to `CONTEXT.md`. Full design in the ADR; summary:

1. **Granularity: claim-level**, reusing ADR 0019's heading-prefix mechanism — but with a
   **distinct tag, `[SUPERSEDED]`**, not `[DEPRECATED]`. The two facts (code drift vs. doc
   lineage) are independent and can land on the same heading, so sharing a tag would
   reintroduce the exact subtlety the user rejected.
2. **Frontmatter: two flat scalars**, `superseded_by` (old page) / `supersedes` (new page) —
   both bundle-relative page paths. Two-directional so ticket 10's cross-document question is
   answerable from either side.
3. **Orthogonal to `status`**, not a fourth value. `status` stays Verify-only; a page can be
   `active` and superseded at once. Folding it into worst-wins was rejected — it would force
   `status` to mean two different things depending on which Operation wrote it.
4. **Ownership: Ingest detects, a structured tool + deterministic apply writes.** A new tool,
   `record_supersession(old_page, section, new_page)` (args only, no freehand edit) dispatches
   to a deterministic function — a sibling to `okf.apply_findings` — that does the heading
   prefix and both frontmatter writes. The model never freehand-edits the old page.
5. **Gated.** Unlike every other Ingest write (confirmed via `router.py`: Ingest has **no**
   existing y/n gate today — only Query→file and Verify→apply do), `record_supersession`
   queues as a pending record and requires human confirmation before it lands, mirroring
   Verify's `pending_records`/apply pattern. This is new territory (Ingest structurally
   editing an already-published page) running live, once, on stage.
6. **Provenance: no new schema.** `source_docs` (ADR 0019) is already generic; the 2024 doc's
   own git-shaped provenance block gets transcribed the same way SVN blocks are today. Clears
   the map's fog item on this question.
7. **Content: correction-only.** The 2024 doc's sole job is superseding claim 1 (the "Invoice
   creation" section — synchronous `POST /api/v1/invoices` vs. the Kafka event) from the
   existing 2-doc corpus. No new claim introduced. Chosen so the audience sees the doc
   correction and Verify's independent code reading converge on the same answer.

**Handback to ticket 06**: the index badge design must decide how — or whether — the catalog
surfaces `superseded_by`/`supersedes`. This ADR only fixes that the fact is orthogonal to
`status`, not how it renders.
