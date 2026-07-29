# Stored cross-links are relative on disk, promoted only when the target exists, and refreshed after every Operation (amends 0015, 0017)

> **Amended by [ADR 0024](0024-write-path-assumes-wiki-and-dead-links-are-not-links.md).**
> §1's "inert, which is honest" was wrong: xWiki renders an unpromoted `](/services/x.md)`
> as a real clickable `<a href>` that 404s. `XWikiStore` now stores a dangling target as a
> code span instead of a link. §1's *diagnosis* — that the model narrated pages it never
> wrote — was also only half the story; the model was calling `write_file` and being
> rejected, which ADR 0024 fixes at the source.

[ADR 0017](0017-xwiki-stored-link-rewriting.md) made stored cross-links clickable on xWiki by
rewriting each bundle-relative `.md` href to the target's live view URL. A live run against
the demo instance found it still 404s, for three separate reasons — one of which ADR 0017
introduced. `LocalStore`, which ADR 0017 deliberately left alone, turns out to be broken too.

## 1. A dead target was promoted into a confident live URL

`_rewrite_links_out` rewrote every `.md` href without asking whether the page existed — ADR
0017 declined the `walk()` REST call and treated forward-references as a feature. On disk a
link to a page that was never written is merely inert. On xWiki the rewriter turned it into a
`/bin/view/...` URL indistinguishable from a working one, which 404s on click. The demo wiki
had exactly one: a catalog entry for `services/payments-invoicing-integration.md`, a page that
exists nowhere, written by a model that narrated four page creations and performed one.

`XWikiStore.write` now promotes a link **only if the store holds its target**. A
forward-reference stays a plain `.md` href — dead if clicked, but honestly dead, and no longer
laundered into something that looks alive. Measured against the live instance: `walk()` costs
477 ms, a full `write()` 1475 ms, so the check adds ~32% to a write and ~0.5 s per page to an
Operation that already spends minutes in the LLM. Cheap enough to pay; cache it on the store
if a real bundle makes writes slow.

## 2. Nothing in the system could repair a dangling link, and write order decided a link's fate

Two consequences fell out of promotion happening once, at write time, and never being revisited.

**A dangling catalog entry was permanent.** `_check_index_keeps_links` rejected any `index.md`
write dropping a link the current one has, and could not tell a *dropped good entry* from a
*removed dead entry*; `ensure_index_entries` only appends. So the model could not remove it,
the backstop would not, and the rewriter kept publishing it. The guard now intersects the
dropped set with `store.walk()`: dropping a link to a page that does not exist is a repair.
Its original intent is untouched — a clobbering ingest write drops links to pages that *do*
exist, and is still rejected.

**Write order decided a link's fate.** With fix 1 in place, a page linking to one written
later in the same Ingest — which is most of the cross-links Ingest is explicitly asked to
write "both ways" — was stored unpromoted and never revisited, so it would stay inert forever.

`agent.refresh_stored_links` closes both: after Ingest, Lint, and answer-filing it re-stores
every page through `read`/`write`, which re-runs promotion against the wiki as it now stands.
The store's `read` reverses its own rewriting, so a page whose links are already correct
round-trips byte-for-byte and the sweep is a no-op on content. It also **reports** every link
target no page provides, without removing it: OKF §5.3 allows a forward-reference and a
model's phantom page is a human's call, but an unresolvable link is invisible in a rendered
page until someone clicks it, so the Operation says out loud that it is there.

## 3. An anchored link was never rewritten at all

`LINK_RE` required the href to **end** in `.md`, so `](/services/payments.md#capture)` never
matched, was never rewritten, and shipped to xWiki as a raw dead href. Nothing in the corpus
wrote one yet; the `# Verification` section ADR 0019 puts on every page is exactly the anchor a
model starts deep-linking into.

`LINK_RE` now stops at the end of the path — before any `#fragment` and before the closing
`)`. The fragment is not captured, so `findall` keeps yielding bare page paths for the two
callers that do set-membership on them, and the anchor survives verbatim onto the rewritten
URL. The cost is a contract every substitution must honour: **emit `](<new href>` with no
closing paren**, since the original `)` sits outside the match. All three rewriters —
`XWikiStore`, `LocalStore`, and ADR 0015's answer renderer — follow it.

## 4. `LocalStore` was broken too, for the opposite reason

ADR 0017 left `LocalStore` alone, reasoning that "a `.md` link is already the correct,
directly-clickable form for a file on disk." True of the path, false of the leading slash:
`okf.index_entry` emits `* [Title](/{rel})` and the system prompt asks for `[title](/path/page.md)`,
and no markdown renderer resolves a leading slash against the *bundle* root — an editor or a
GitHub preview resolves it against the filesystem or web root, where nothing is. Every
cross-link in the local bundle was dead on click, catalog included.

`LocalStore` now gets the same `write`/`read` seam `XWikiStore` has: on disk a link becomes a
true relative path (`services/payments.md` from the root `index.md`, `../runbooks/x.md` from
`services/payments.md`), and `read` converts it back, so grep, Lint, Verify and
`ensure_index_entries`' membership test keep seeing the plain bundle-relative convention.
A link stored *with* a leading slash is passed through untouched on read: `_rewrite_links_out`
never emits one, so the slash unambiguously marks a bundle authored before this change.

## Consequences

This is the third narrowing of [ADR 0012](0012-okf-on-xwiki-mapping.md)'s "byte-for-byte"
claim, and the first to touch the *local* store, which had been the untouched reference
implementation. Round-tripping a page through `write`/`read` now normalizes a link's spelling
on **both** backends. Functionally the link is unchanged and every layer above the store still
sees one convention; only the exact bytes on disk differ from what the model typed.

Rejected: **auto-deleting a dangling catalog entry.** It fights OKF §5.3, and the demo wiki's
current dead entry is evidence of a real failure mode, not garbage. Making removal *possible*
and *visible* is the fix; deciding which dangling links to prune is a content judgment.
