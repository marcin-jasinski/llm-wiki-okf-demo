# Verification section v2: embedded code excerpts, and a self-refreshing catalog badge (amends ADR 0019)

Two upgrades to what a generated page shows a human in the room, grouped because they answer
the same question: is the wiki legible to an audience, or only to a retriever?

## A — embedded code excerpts beside each finding

Every finding already carries two mandatory `file:line` citations
([ADR 0018](0018-verify-operation.md)): `found_at` and `reachable_from`. Today they render as
plain strings. They now also render the actual lines from `code/` in a fenced block, so the
2019 claim and the code that contradicts it sit in one screenful.

**Fixed line window, not brace-matching.** A small window around the cited line (a default of
±3–4 lines is ticket 08's to tune) — not the enclosing method. Brace-matching is a small parser
this repo has deliberately avoided; ticket 01 of the old map measured that no AST parser was
needed at this scale, and that conclusion is not worth overturning for a cosmetic upgrade.

**Both citations, when both resolve to a real `file:line`.** Reachability is the whole point of
the schema — showing only `found_at` would hide the live code path that actually matters. When
`reachable_from` is a "nothing calls this" statement rather than a citation (the `unreachable`
case), there is nothing to excerpt there and none is shown.

**Degrade visibly, never silently, on a bad citation.** If the cited file or line doesn't
resolve under `code/`, the finding is kept exactly as `render_verification` renders it today —
plain citation text — with an explicit marker appended, e.g. `(excerpt unavailable — line not
found)`. The finding is never dropped and never forced to a different outcome: a citation error
is not evidence the claim is wrong, and dropping findings on a bad line number would let the
model make drift disappear from the page by being sloppy about citations.

**No staleness concern.** The `# Verification` section is already replaced wholesale on every
re-verify (`_replace_section`, unchanged by this ADR); excerpts are sliced fresh every time
`render_verification` runs, inside the same section. Nothing caches.

**Bullets, not a table — structural, not stylistic.** [ADR 0021](0021-stored-link-integrity.md)
established (and ticket 01 of this map verified live) that xWiki's CommonMark renders markdown
tables. That is irrelevant here: a fenced code block is a block-level element, and CommonMark
table cells are single-line — a multi-line excerpt cannot live inside a table cell without
dropping to raw HTML. The bullet-per-finding shape `render_verification` already produces
stays exactly as it is; excerpts nest under it as additional fenced blocks.

## B — page status as a catalog badge

`Verify` already writes `status` to a page's frontmatter, and `okf.index_entry` already parses
frontmatter into a catalog line. Surfacing `status` there turns `index.md` into a trust
dashboard: open it, see at a glance what is green and what went red.

**Rendering: an emoji prefix on the entry line.**

```
* 🟢 [Payments → Invoicing integration](/services/payments-invoicing.md) - How a captured payment becomes an invoice.
```

| `status` | Badge |
|---|---|
| `active` | 🟢 |
| `drift_detected` | 🔴 |
| `unverified` (Verify ran, could not determine) | 🟡 |
| `deprecated` (human-set) | ⚫ |
| *(no `status` key at all — never verified)* | *(no badge — bare entry)* |

Chosen over a text tag for projector legibility, at the cost of relying on emoji rendering in a
terminal or a plain editor — an acceptable tradeoff since the projector is the primary audience
for this specific feature.

**OKF conformance: an extension, not a violation.** §6 specifies the entry shape as
`* [Title](url) - description`; §9's conformance checks are structural (parseable frontmatter,
non-empty `type`, reserved files following §6/§7) and its permissive rules govern frontmatter
keys and missing files — nothing constrains the entry line's exact text. A badge prefix is a
local extension to the entry line, the same status ADR 0019's frontmatter keys already have.

**A page with no `status` key gets no badge — bare, not "unverified".** `status: unverified`
means Verify ran and could not determine an outcome; the *absence* of `status` means Verify has
never touched the page at all, which is a different fact and must look different. This matters
beyond this map: Meridian ([`docs/demo.md`](../../docs/demo.md)) has no Code Root and never
runs Verify, so every one of its pages has no `status` key. Badging those pages "unverified"
would be a visible regression in the first demo purely to decorate the second; the bare rule
(`if "status" not in fm: skip`) avoids it by construction. Ticket 12 checks this holds against
the real Meridian bundle.

**Freshness: a targeted refresh at apply time, not full regeneration.**
`agent.ensure_index_entries` only ever appends entries for pages missing from the catalog — it
never rewrites an existing line, so a page that goes `active → drift_detected` keeps a stale (or
absent) badge forever. The fix is a new deterministic step, a sibling to
`ensure_index_entries`, called wherever a page's frontmatter status changes (today:
`apply_pending_records`; later: the supersession apply step from
[ADR 0022](0022-explicit-supersession.md), though supersession does not change `status`, only
its own orthogonal keys): find that *one* page's existing line by matching its link href, and
rewrite only its badge. Every other line — content, order, section grouping — is untouched.

This was chosen over full deterministic regeneration of `index.md`, which would flatten the
model's `# Section` groupings into an ungrouped list and break `ensure_index_entries`'
"only ever appends, never removes or reorders" contract wholesale — a promise
[ticket 08](../../.scratch/presentable-legacy-demo/issues/08-build-verification-section-v2.md)
notes three call sites (Ingest, Lint, answer-filing) rely on. Targeted refresh keeps that
contract true for every entry it doesn't touch, and only ever changes a badge, never a line's
position or its description text.

**Consequence: the re-verify beat now visibly flips a badge.** Because the refresh happens at
the same apply step that writes new `status` frontmatter, a page that goes `active → 🟢` to
`drift_detected → 🔴` after the re-verify beat shows that flip in the catalog too, not only on
the page itself — the single most audience-legible moment available in the live run
[ticket 13](../../.scratch/presentable-legacy-demo/issues/13-live-run-and-walkthrough.md)
captures. This was the design goal, not a separate feature.

## Consequences

Ticket 08 builds: excerpt slicing in/beside `okf.apply_findings`, the emoji badge in
`okf.index_entry`, and the targeted-refresh function called from `apply_pending_records` (and
wherever ADR 0022's supersession apply lands, if it also touches `status` — it does not,
currently). Ticket 12 re-checks Meridian's catalog shows no badges at all, confirming the
bare-when-absent rule holds against a real bundle that has never run Verify.

Rejected: brace-matched excerpts; a markdown table for the Verification section; a text-tag
badge; badging a page with no `status` as "unverified"; full deterministic index regeneration.
