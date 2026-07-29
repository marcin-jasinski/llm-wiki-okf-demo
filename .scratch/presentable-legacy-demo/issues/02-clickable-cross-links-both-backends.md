# Task: every stored cross-link clickable, on both backends

Labels: wayfinder:task
Status: closed (2026-07-27)
Assignee: Marcin (claimed 2026-07-27)
Blocked-by: — (frontier; [ticket 01](01-diagnose-broken-cross-links.md) closed 2026-07-27)
Map: ../MAP.md

## Question

Make a link in a stored wiki page work when someone clicks it — in the xWiki UI, and in an
editor / GitHub preview of `demo/wiki/`.

Three halves now — ticket 01 found a second, independent cause. All three are specified.

### Half A — link integrity (xWiki), per [ticket 01](01-diagnose-broken-cross-links.md)

**Confirmed:** the machinery is correct; the *target* is missing. One of `index.md`'s four
catalog links points at `services/payments-invoicing-integration.md`, a page that exists
nowhere in the wiki. `_rewrite_links_out` turns that dead-but-honest `.md` href into a
confident-looking live URL that 404s.

Ticket 01's own framing above still holds — the indefensible part is the *promotion*, not
the forward-reference — but it found a second fact that makes a pure "don't promote"
fix insufficient:

> **Nothing in the system can repair a dangling catalog entry.**
> `_check_index_keeps_links` (`primitives.py:91`) rejects any `index.md` write missing a link
> the current one has, and cannot distinguish *dropped good entry* from *removed dead entry*.
> `ensure_index_entries` (`agent.py:354`) only appends. So the dead link is **permanently
> protected**: the model can't remove it, the backstop won't, and the rewriter keeps
> publishing it as live.

So Half A is two changes, and the split matters:

1. **Don't promote a dead link.** `_rewrite_links_out` rewrites only links whose target the
   store actually has. This is the ADR-0017-compatible part — a forward-reference stays a
   forward-reference (OKF §5.3 tolerated, ADR 0017 intended), it just stops *looking* alive.
   Cost is the `walk()` REST call per write ADR 0017 declined to pay; at demo scale (5 pages)
   that is one extra GET, and `write` already round-trips REST. Measure it, don't assume.
2. **Let a dead entry be removed.** Teach `_check_index_keeps_links` that dropping a link to
   a page that does not exist is legal. The guard exists to stop an ingest clobbering the
   catalog with only its own entry — that intent is preserved exactly, since a clobbering
   write drops links to pages that *do* exist. Cheapest correct form is a `store.walk()`
   membership test on the dropped set.

**Do not** auto-delete dead entries — that fights OKF §5.3 and the current wiki state is
demo evidence, not garbage. Making removal *possible* is the fix; whether to actually prune
`payments-invoicing-integration` is [ticket 05](05-author-six-doc-corpus.md)'s call, since it
re-authors the corpus anyway.

### Half A′ — fragment links are never rewritten (xWiki)

Independent cause, found by ticket 01, not previously ticketed. `LINK_RE` requires the href
to **end** in `.md`, so `](/services/payments.md#capture)` never matches, is never rewritten,
and ships to xWiki as a raw dead href — verified in rendered HTML.

Nothing in the corpus writes one *yet*. [Tickets 06](06-verification-section-v2.md)/[08](08-build-verification-section-v2.md)
add a `# Verification` heading to every page, which is exactly the anchor a model starts
deep-linking into. Fix `LINK_RE` to carry an optional `#fragment` and re-append it after
rewriting; the anchor must survive to the live URL. Note `LINK_RE` is shared with ADR 0015's
answer renderer and with `ensure_index_entries`' membership test — a widened group that now
includes the fragment would break that test, so capture the fragment **separately**.

### Half B — the local backend (approved 2026-07-27, independent of ticket 01)

`okf.index_entry` (`wikiagent/okf.py:100`) emits `* [Title](/{rel})`, and the system prompt
tells the model to cross-link as `[title](/path/page.md)`. OKF §5.1 permits that
bundle-relative form, but **no markdown renderer resolves a leading slash against the bundle
root** — it resolves against the filesystem or web root. So on the local backend it is not
just the catalog: every cross-link in every concept page is dead on click.

ADR 0017 explicitly left `LocalStore` alone, reasoning that "a `.md` link is already the
correct, directly-clickable form for a file on disk." True of the path; false of the leading
slash.

**Approved approach:** give `LocalStore` the same `write`/`read` rewriting seam `XWikiStore`
already has — store what the model wrote, but convert to a true relative path on the way to
disk (`services/payments.md` from root `index.md`; `../runbooks/x.md` from
`services/payments.md`), and convert back on read so grep, Lint, Verify and the Query
answer's `known`-pages check keep seeing the plain bundle-relative convention they expect.
Same pattern as ADR 0016 (frontmatter) and ADR 0017 (xWiki links).

Watch for:

- **Round-tripping.** ADR 0017 already narrowed ADR 0012's "byte-for-byte" claim once. This
  narrows it again, on the *local* store this time, which had been the untouched reference
  implementation. Say so in the ADR.
- `LINK_RE`'s optional leading slash (`/?`) means the relative form still matches on the way
  back in — verify that, do not assume it.
- `okf.check_pages` / `check_bundle` conformance checks, and `ensure_index_entries`'
  `linked = set(okf.LINK_RE.findall(index))` membership test, which compares against
  bundle-relative page paths. If `read` reverses correctly this is a no-op, which is exactly
  what the test should assert.
- ADR 0015's `_rewrite_links` for rendered Query answers is a **third** path over the same
  links. Confirm it still behaves; it is the one the user did *not* report as broken.

### Deliverable

The fix, an ADR (next free number 0021 — coordinate with ticket 04, which also wants one),
and tests. Both demos share this code, so ticket 12 re-checks Meridian afterwards.

## Comments

### Resolution (2026-07-27)

All three halves fixed, plus **a fourth problem the ticket's own Half A would have created**.
[ADR 0021](../../../docs/adr/0021-stored-link-integrity.md) records the whole thing; two new
terms in `CONTEXT.md` (**Stored Link Form**, **Dangling Link**). 149 tests pass, live xWiki
test included; verified end to end against `WikiDemo`'s instance on `ovh-private-vps:8080`.

#### The fourth problem: Half A.1 alone would have broken the *good* links

Half A.1 as specified — promote a link only if the target exists — is correct, and the ticket
accepted the consequence that "a forward-reference stays a forward-reference". But promotion
happens **once, at write time, and nothing ever revisits a stored link**. During an Ingest the
model writes page A (linking B), then B, then `index.md`. At the moment A was stored, B did
not exist. So A's link to B would have been stored unpromoted and stayed that way *forever* —
and "cross-linked both ways" is exactly what `INGEST_PROMPT` asks for. Half A.1 on its own
would have converted one dead catalog link into most-of-the-cross-links dead.

The fix is the same mechanism ticket 01 said was missing: **a repair path**.
`agent.refresh_stored_links` re-stores every page through `read`/`write` after Ingest, Lint,
and answer-filing, re-running promotion against the wiki as it now stands. Write order stops
deciding a link's fate. The store's `read` reverses its own rewriting, so a page whose links
are already right round-trips byte-for-byte — the sweep is a no-op on content.

#### What shipped

| | change |
|---|---|
| Half A.1 | `XWikiStore._rewrite_links_out` promotes only a link whose target `walk()` holds. |
| Half A.2 | `_check_index_keeps_links` intersects the dropped set with `store.walk()` — dropping a link to a page that does not exist is a repair, not a regression. |
| Half A′ | `LINK_RE` stops at the end of the path, before `#fragment` and before `)`. |
| Half B | `LocalStore` gets the same `write`/`read` seam: relative on disk, bundle-relative to every caller. |
| new | `refresh_stored_links` — the post-Operation sweep, and the dangling-link report. |

**`LINK_RE`'s new contract.** `\]\(/?([^)\s#]+\.md)(?=[)#])` — the fragment is matched by a
*lookahead*, so it is neither captured nor consumed. That was the cheapest way to satisfy the
ticket's "capture the fragment **separately**" constraint: `findall` still yields bare page
paths, so `ensure_index_entries`' and `_check_index_keeps_links`' membership tests needed **no
change at all** (the no-op the ticket predicted — `test_ensure_index_entries_backfills_missing_page`
asserts it). The cost is a contract every substitution must honour, documented at the regex:
**emit `](<new href>` with no closing paren**. All three rewriters follow it, ADR 0015's
answer renderer included (Half B's third-path check — confirmed, with a new anchor test).

#### The dangling link is now *honest*, but it is still a 404 on click

Worth being blunt about, because it is the gap between this ticket and the map's destination.
A dangling entry is no longer laundered into a live URL — but it still renders as an `<a>`,
and a reader clicking it still gets nothing. The ticket ruled out auto-deleting it, correctly.
So `refresh_stored_links` **returns the dangling targets** and Ingest/Lint print them:

```
[links] these cross-links point at pages that do not exist — a reader clicking
one gets nothing. Write the page or drop the link: services/ghost.md
```

That is the smallest thing that turns an invisible failure into a visible one. **Actually
pruning `services/payments-invoicing-integration.md` remains [ticket 05](05-author-six-doc-corpus.md)'s
call** — it is now *possible* (Half A.2), which it was not before.

#### Live verification (throwaway space, ticket 01's reproduction rebuilt)

`index.md` written *before* its targets, carrying a forward-reference, a ghost entry, and an
anchored link. Anonymous GET of every href in the rendered page:

| stored href after the sweep | GET |
|---|---|
| `…/bin/view/<space>/services/invoicing-api` (forward-ref, healed) | **200** |
| `/services/payments-invoicing-integration.md` (ghost — **not** promoted) | 404, and no longer disguised |
| `…/bin/view/<space>/services/invoicing-api#Verification` (anchor survived) | **200** |

`read()` returned all three in plain bundle-relative form, anchor included.

#### Measured, per the ticket's "measure it, don't assume"

Against the live instance: `walk()` **480 ms**, a full `write()` **1462 ms** — the existence
check adds **~33%** to a write, ~0.5 s per page to an Operation that spends minutes in the LLM.
Paid, not optimised; the `ponytail:` comment on `XWikiStore.write` names the cache as the
upgrade path. The sweep itself: **3.9 s for 2 pages**, so ≈2 s/page — [ticket 11](11-measure-full-run.md)
should count it, and at 15–20 pages it is 30–40 s of REST per write Operation, which is the
first number in this map that could plausibly want the concurrency in the fog.

#### Notes for later tickets

- **[Tickets 06](06-verification-section-v2.md)/[08](08-build-verification-section-v2.md)** may
  now deep-link `#Verification` freely — anchors survive to the live URL. Note xWiki generates
  its own heading anchor ids; the fragment is passed through verbatim, not translated.
- **[Ticket 09](09-one-command-demo-setup.md)/[13](13-live-run-and-walkthrough.md):** the live
  `WikiDemo` space still holds pages stored under the old form, including the promoted ghost
  entry. Running any write Operation now de-promotes it; a from-scratch re-ingest avoids the
  question entirely. `demo/wiki/` on disk is empty, so the local backend has nothing to migrate.
- **[Ticket 12](12-recheck-meridian-demo.md):** both backends' storage changed, so Meridian's
  re-check is load-bearing, not a formality.
