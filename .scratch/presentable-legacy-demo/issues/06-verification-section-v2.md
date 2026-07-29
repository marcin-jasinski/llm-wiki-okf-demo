# Grilling: Verification section v2 — embedded code excerpts and index status badges

Labels: wayfinder:grilling
Status: closed (2026-07-27)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

Design what a generated page looks like to a human in the room. Two changes, both amending
[ADR 0019](../../../docs/adr/0019-okf-drift-schema.md), grouped because they answer the same
question: *is the wiki legible to an audience, or only to a retriever?*

### A — embed the real code excerpt beside each finding

Today a finding cites `PaymentService.java:59` as a plain string. The upgrade is a fenced
Java block underneath it showing the actual lines, so the 2019 claim and the code that
contradicts it sit in one screenful.

The mechanism is the repo's usual split, and the reason this is cheap: **the model already
names the file and line** in every finding's two mandatory citations (ADR 0018). A
deterministic step reads and slices — no new judgment, no new prompt surface.

To settle:

1. **How many lines?** A fixed window around the cited line, or the enclosing method? The
   enclosing method reads far better but needs brace-matching — a small parser this repo has
   so far avoided (ticket 01 of the old map measured that no AST parser was needed, and that
   conclusion is worth not overturning for cosmetics).
2. **Which citation gets an excerpt** — the found-at, the reachable-from, or both? Both is
   the honest answer (reachability is the whole point of the schema) and also twice the page
   volume. Decide deliberately.
3. **What happens when the line number is wrong or the file moved?** The model picks it; it
   will sometimes be off. Degrade to the plain citation, or fail the finding? Silence is not
   an option — an excerpt showing the wrong lines is worse than no excerpt.
4. **Staleness.** The Verification section is replaced wholesale on every re-verify (ADR
   0019), so excerpts refresh with it — confirm that holds and that nothing caches. The
   re-verify beat edits `PaymentService.capture`, so a stale excerpt would be visible on
   stage.
5. **Bullets or a table?** **Answered by [ticket 01](01-diagnose-broken-cross-links.md):
   xWiki's CommonMark does render markdown tables** — real `<table>`/`<th scope="col">`
   markup, with inline `` `code` `` surviving inside cells (verified on a live probe page).
   ADR 0019's bullets were a workaround for an unverified assumption, not a constraint, so
   the choice is now free. It is still not obviously a table: with multi-line fenced blocks
   per finding, a table may be the wrong container regardless of support — judge on the real
   render.

### B — page status in the `index.md` catalog

Verify already writes `status: active | drift_detected | unverified` to each page's
frontmatter, and `okf.index_entry` (`wikiagent/okf.py:92`) already parses frontmatter to
build the catalog line — it reads `title` and `description` and ignores the rest. Surfacing
status turns the catalog into a trust dashboard: open `index.md`, see at a glance what is
green and what went red.

To settle:

1. **Rendering.** Emoji, a text tag, a prefix? It must survive `.docx`-free plain markdown,
   the xWiki CommonMark renderer, and a terminal. Emoji is the most legible on a projector
   and the most fragile everywhere else.
2. **OKF conformance.** §6 specifies the entry shape as
   `* [Title](relative-url) - short description`. Does a status badge fit inside "short
   description", or is it an extension? OKF permits unknown additional frontmatter keys but
   this is body syntax, not frontmatter — check §6 and §9's conformance rules properly rather
   than assuming, and record the reading.
3. **Freshness.** `ensure_index_entries` only ever **appends** entries for pages missing from
   the catalog — it never rewrites an existing line. So a page that goes from `active` to
   `drift_detected` keeps its stale badge forever unless something updates it. **This is the
   crux of part B**, and a badge that lies is worse than no badge. Options: make the apply
   step refresh catalog lines for pages it touched, regenerate the whole catalog
   deterministically, or drop the badge. Do not build it without answering this.
4. **Does the re-verify beat visibly flip a badge?** If yes, that is the single most
   audience-legible moment available — a catalog line turning red because someone touched the
   code. Design toward it.

### Deliverable

A written design for ticket 08 to build, and an ADR amending 0019 (or an explicit note in
that ADR if the change is small enough not to warrant its own).

## Comments

### Resolution (2026-07-27)

**[ADR 0023](../../../docs/adr/0023-verification-section-v2.md).** Summary:

**Part A — excerpts:**
1. **Fixed line window**, not brace-matching — keeps the "no AST parser needed" conclusion
   from the old map's ticket 01 intact.
2. **Both citations** get an excerpt when both resolve to a real `file:line`; `unreachable`
   findings' "nothing calls this" has nothing to excerpt.
3. **Degrade visibly** on a bad citation — plain citation kept, `(excerpt unavailable...)`
   marker appended, finding never dropped.
4. **No staleness concern** — the section is already replaced wholesale every re-verify;
   excerpts are sliced fresh inline, nothing caches.
5. **Bullets stay the container** — structural, not stylistic: multi-line fenced code can't
   live inside a CommonMark table cell.

**Part B — index badges:**
1. **Emoji prefix**, mapped 🟢 `active` / 🔴 `drift_detected` / 🟡 `unverified` / ⚫ `deprecated`.
2. **OKF conformance**: an extension to §6's entry shape, not a violation — §9's conformance
   checks are structural and don't constrain entry-line text.
3. **Bare when `status` is absent** (never verified) — distinct from `unverified` (verified,
   undetermined). Guards against Meridian's pages (no Code Root, never runs Verify) sprouting
   badges they never earned — ticket 12 checks this against the real bundle.
4. **Targeted refresh at apply time**, not full regeneration — a new function, sibling to
   `ensure_index_entries`, rewrites only the touched page's badge by href match. Keeps the
   append-only contract true for every entry it doesn't touch.
5. **Emergent consequence**: because refresh happens at the same apply step that writes
   `status`, the re-verify beat now visibly flips a catalog badge green→red — the
   audience-legible moment the ticket wanted, not a separate feature.

**Handback to ticket 12**: verify Meridian's catalog shows zero badges (no page there ever
gets a `status` key) before calling the shared-code changes clean.
