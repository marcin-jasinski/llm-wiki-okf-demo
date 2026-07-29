# Diagnose: stored cross-links 404 in the xWiki UI

Labels: wayfinder:research
Status: closed (2026-07-27)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

Why does clicking a catalog link on a rendered xWiki page 404, when [ADR
0017](../../../docs/adr/0017-xwiki-stored-link-rewriting.md) exists specifically to
prevent that? Reproduce it, find the actual cause, and report — **do not fix it here**
(ticket 02 owns the fix, and its shape depends entirely on this answer).

Reported by the user 2026-07-27: links in `index.md` are broken, observed **in the xWiki
UI** (not on local disk, not in the rendered Query answer HTML).

### What has already been ruled in and out from reading the code

The string-level rewriting machinery looks correct. `XWikiStore.write` calls
`_rewrite_links_out` (`wikiagent/store.py:139`), which maps each `LINK_RE` match through
`page_url()`; `read` reverses it. `_to_xwiki_markdown` runs *before* the rewrite, and only
touches the frontmatter block, so it cannot eat a body link.

Leading hypothesis, and the first thing to test:

> **`_rewrite_links_out` never checks the target exists.** ADR 0017 deliberately allows
> forward-references to not-yet-written concepts ("would cost a `walk()` REST call per
> write"). So a link the model wrote to a path that was never created gets rewritten into a
> confident-looking live URL that 404s. On local disk that link is merely inert; on xWiki
> the rewriter actively makes a dead link *look alive*.
>
> `agent.ensure_index_entries` (`wikiagent/agent.py:354`) does not save you here: it only
> **appends** entries for pages missing from the catalog. It never repairs an entry the
> model already wrote pointing somewhere wrong.

If that is the cause, the bug is a **link-integrity** problem, not a link-*format* problem,
and ticket 02 changes shape completely.

Other candidates worth eliminating while you are in there:

- `LINK_RE = r"\]\(/?([^)\s]+\.md)\)"` (`wikiagent/okf.py:20`) requires the href to *end* in
  `.md`. A link carrying a fragment — `](/services/payments.md#capture)` — does not match,
  is never rewritten, and ships to xWiki as a raw `.md` href.
- Case/name normalisation: `_to_ref` uses the filename verbatim as the xWiki page name.
  Confirm xWiki does not capitalise or otherwise transform it, which would make `page_url`'s
  computed URL correct-looking but wrong.
- Nested-space URL form: `page_url` builds `/bin/view/<space>/<dirs…>/<name>`. Confirm
  against a real xWiki nested-space URL for a page two levels deep — one level may work
  while two do not.

### Deliverable

A short written finding: the reproduction, the cause, and which of the above (or what else)
it was. If more than one is real, say so — the leading-slash story and the integrity story
are not mutually exclusive, and the user has already approved fixing the local backend
regardless.

### Also establish, cheaply, while an xWiki session is open

Does xWiki's CommonMark render a **markdown table**? It is in the map's fog, it blocks
nothing, and it is thirty seconds of work once a page is up. Ticket 06 wants the answer.

## Comments

### Resolution (2026-07-27)

**The leading hypothesis was right, and there is a second, worse half to it that was not
on the list.** The bug is **link integrity, not link format** — and the integrity problem
is *self-perpetuating*, because the index guard actively protects the dead link.

Reproduced against the live instance (`WikiDemo` on `ovh-private-vps:8080`), with the
2-doc corpus already ingested there.

#### The reproduction

`index.md` carries four catalog links. Three resolve; one 404s:

| catalog link | anonymous GET |
|---|---|
| `services/payments-invoicing-integration.md` | **404** |
| `services/invoicing-api.md` | 200 |
| `services/payment-states.md` | 200 |
| `services/payments-oncall-runbook.md` | 200 |

`XWikiStore.walk()` returns exactly `index.md`, `log.md`, and those **three** concept
pages. A wiki-wide REST search for `payments-invoicing-integration` finds nothing. The page
does not exist and never did — **the link is a forward-reference to a page that was never
written**, rewritten by `_rewrite_links_out` into a confident-looking live URL.

The rewriting machinery itself is correct end to end: `write` emits the live URL, `read`
reverses it back to `/services/invoicing-api.md`, and content round-trips byte-for-byte
(blank lines included). ADR 0017 works exactly as specified. It just has nothing to say
about a target that isn't there.

#### The part that changes ticket 02: nothing can repair it

`_check_index_keeps_links` (`wikiagent/primitives.py:91`) rejects any `index.md` write whose
link set is missing a link the current one has. It cannot tell a *dropped good entry* from a
*removed dead entry*, so once a dangling link lands in the catalog it is **permanent**:

```
wiki/index.md must keep every existing catalog entry: this write drops the
link(s) to ['services/ghost.md']. Read the current index.md and add to its
entries instead of replacing them.
```

(verified directly against `Primitives.write_file` with a `LocalStore`.)

And `ensure_index_entries` (`wikiagent/agent.py:354`) only ever **appends** entries for
unindexed pages — it never inspects existing ones. So: the model cannot remove it (guard),
the backstop will not remove it (append-only), and the rewriter will keep publishing it as a
live URL. **There is no path in the system that repairs a dangling catalog link.** Ticket 02
therefore needs a *repair* step, not merely a *validation* step — and the guard needs to
learn the difference between dropping a link to a page that exists and dropping one to a page
that doesn't.

#### How it got there

The model narrated writes it never performed. `log.md` records four ingest runs naming
**seven** distinct concept pages as created; **three** exist. Two entries name
`services/payments-service.md`, `services/invoicing-service.md`, `concepts/payment-states.md`
— none were ever written. `append_log` takes model-supplied text, so the log is *narration,
not evidence*. This is the same failure mode as the `run_tool_loop` `required_tool` bug fixed
in `6b34456` (a model announcing "I will now write the page…" with no tool call). That fix
lowers the rate; it does not repair the wiki, and it does not make dangling links impossible.

#### Second real cause, independent of the first: fragment links

`LINK_RE = r"\]\(/?([^)\s]+\.md)\)"` requires the href to **end** in `.md`. Verified:

```
LINK_RE match '/services/payments.md'          -> True
LINK_RE match '/services/payments.md#capture'  -> False
```

An anchored link is never rewritten and ships to xWiki raw. Confirmed in rendered HTML on a
live probe page:

```html
<a href="/sub/deeper/MixedCase-Page.md#reached">frag</a>   <!-- dead -->
<a href="http://…/bin/view/LinkProbe/sub/deeper/MixedCase-Page">deep</a>   <!-- alive -->
```

Not currently triggered — nothing in the corpus writes a fragment link yet. But tickets 06/08
add a `# Verification` section per page, which is precisely the thing a model starts
deep-linking into. Cheap to close now, expensive to discover on stage.

#### Ruled out

- **Case / name normalisation.** xWiki does not transform the page name: `MixedCase-Page`
  was served verbatim at `page_url`'s computed URL, 200.
- **Nested-space URL depth.** Fine at three levels (`LinkProbe/sub/deeper/MixedCase-Page`,
  200). The demo only uses two, and one of those (`invoicing-api`) already resolves live.
- **`_to_xwiki_markdown` eating a body link.** It touches the frontmatter block only;
  round-trip confirmed byte-for-byte.

#### The local backend is broken too, for a different reason

The stored form is root-absolute: `](/services/invoicing-api.md)`. Opened in an editor or a
GitHub preview of `demo/wiki/`, a leading-slash href resolves against the **repo root**, not
against `demo/wiki/` — so it is dead there as well. That one *is* a format problem, and ADR
0017 §last-paragraph explicitly normalises the leading slash *into* existence. Ticket 02
owns both halves; they are unrelated fixes.

#### Bonus — the map's table question, answered

**xWiki's CommonMark renders markdown tables.** A live probe produced real
`<table>`/`<th scope="col">` markup with inline `<code>` surviving inside cells. Ticket 06 is
free to use a findings table; ADR 0019's bullets were a workaround for an unverified
assumption, not a constraint.
