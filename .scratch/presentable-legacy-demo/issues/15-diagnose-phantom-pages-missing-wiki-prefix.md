# Diagnose: Ingest writes silently fail — the model drops the `wiki/` path prefix

Labels: wayfinder:research
Status: closed (2026-07-28)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

An Ingest run narrated creating six pages (`sources/payments-api-integration-contract.md`,
`concepts/payments-api.md`, and four more). None exist on xWiki; there is no `concepts`
space at all. Separately, `services/payments-invoicing-integration.md` carries links to
`services/payments-service.md` and `services/invoicing-service.md`, neither of which exists.

Ticket 01 blamed "the model narrated writes it never performed" and left it there. That
was the symptom, not the cause. Find the cause.

## Resolution (2026-07-28)

**The model *did* call `write_file`. Every call was rejected by the sandbox, the errors were
returned to the model, and it reported success anyway.** The dangling links are downstream
of the same failure — not a separate bug.

### The cause: two incompatible path vocabularies in one prompt

`write_file` takes a *virtual* path rooted at one of `wiki/`, `sources/`, `code/`
(`primitives._split`, `wikiagent/primitives.py:37`). Writes are legal only under `wiki/`.

`OKF_CONVENTIONS` (`wikiagent/agent.py:135`) teaches the model *bundle-relative* paths and
never mentions the `wiki/` root prefix for the `path` argument:

> Cross-link related concepts with bundle-relative markdown links: `[title](/path/page.md)`.
> Always place concept and source-summary pages in a subdirectory named for their kind
> (e.g. `services/`, `runbooks/`, `incidents/`, `sources/`)

So the model writes `services/x.md` — the form the prompt spends four bullets teaching it —
and the sandbox rejects it. Reproduced directly:

```
write_file('sources/payments-api-integration-contract.md')
  -> SandboxError: write_file is only allowed inside wiki/
write_file('concepts/payments-api.md')
  -> SandboxError: path must start with wiki/, sources/, code/: concepts/payments-api.md
write_file('wiki/concepts/payments-api.md')
  -> wrote wiki/concepts/payments-api.md
```

**`sources/` is the worst case, and it is in the prompt by name.** It is simultaneously an
OKF subdirectory kind *and* a read-only sandbox root. `write_file("sources/x.md")` does not
even get the corrective "path must start with wiki/" message — it gets "write_file is only
allowed inside wiki/", which reads to a model as *source summaries may not be written at
all*, not as *you forgot a prefix*. That is a namespace collision in the design, not a
prompt typo.

The failure is **intermittent** because nothing forces the prefix — the model guesses.
`wiki/log.md` shows both outcomes in one seven-run session (the `wrote:` line is mechanical,
from ticket 14; the prose is the model's own narration):

| run | narrated | `wrote:` | prefix used |
|---|---|---|---|
| 07:23:26 | 6 pages | *(absent — zero writes)* | none |
| 07:23:45 | 5 pages | `index.md` | none |
| 07:24:02 | 2 pages | `index.md` | none |
| 07:24:17 | 2 pages | `services/…, sources/…` | `wiki/` |
| 07:24:44 | 1 page | `playbooks/payments-oncall.md` | `wiki/` |

The two runs that narrated `wiki/`-prefixed paths are exactly the two that wrote anything.
`index.md` lands even in the failing runs because `ensure_index_entries`
(`wikiagent/agent.py:376`) is deterministic Python and does not go through the model.

**Ticket 14's `wrote:` line already exposed this and nobody read it.** Entry 1 has *no*
`wrote:` line — the log was truthfully recording zero writes under six lines of confident
prose. The fidelity fix worked; it just has no teeth.

### Why the loop let the run finish: `required_tool` checks the call, not the result

`run_tool_loop` (`wikiagent/agent.py:318`) sets `required_tool_called = True` on the tool
*name* appearing in `m.tool_calls`, before dispatch and regardless of outcome:

```python
for c in m.tool_calls:
    if c.function.name == required_tool:
        required_tool_called = True
```

The 6b34456 guard was built for a model that narrates *instead of* calling. It does nothing
for a model that calls, fails, and narrates — the exact case here. Six `error:` tool results
went back into the context, the model ignored them, and the loop treated the closing prose
as a finished Ingest.

### The broken links are the same bug, one hop later

`services/invoicing-service.md` and `services/payments-service.md` were narrated in the
07:23:45 run and never written. `services/payments-invoicing-integration.md` cross-linked to
them as INGEST_PROMPT instructs ("cross-linked both ways"). Live state confirms it:

```
xWiki pages:  index.md, log.md, playbooks/payments-oncall.md,
              services/payments-invoicing-integration.md,
              sources/payments-invoicing-integration-design.md   (5 total)

dangling:  index.md                              -> sources/payments-invoicing-data-model-docx.md
           playbooks/payments-oncall.md          -> services/payments-invoicing-integration-design.md
           services/payments-invoicing-integration.md
                                                 -> services/payments-service.md,
                                                    services/invoicing-service.md
```

Fix the prefix and these targets exist; `refresh_stored_links` promotes them on the next
Operation and the links go live. **No separate link fix is needed for the reported symptom.**

### But ADR 0021's "inert is honest" is wrong in a browser

Worth fixing on its own, independently of the above. ADR 0021 leaves an unresolvable link as
a plain `.md` href rather than promoting it, on the grounds that this is "inert, which is
honest". Verified against the live render — it is not inert:

```
stored:    ](/services/payments-service.md)
rendered:  <a href="/services/payments-service.md">…</a>
clicked:   GET http://ovh-private-vps:8080/services/payments-service.md -> 404
```

A root-absolute `.md` href is a live, clickable link to nothing. It resolves against the
xWiki *web root*, not the space. To a reader it is indistinguishable from a working link
until they click — which is precisely the outcome ADR 0021 set out to prevent, arrived at
from the other direction. A dangling target should render as non-link text (or a visibly
marked stub), not as an `<a href>`.

`_dangling_note` (`wikiagent/agent.py:488`) does report all of these after every write
Operation. The report is correct and was ignored — same as the `wrote:` line.

## Fixed (2026-07-28) — [ADR 0024](../../../docs/adr/0024-write-path-assumes-wiki-and-dead-links-are-not-links.md)

All three, plus one latent crash the work surfaced.

1. `write_file` assumes `wiki/` when the path lacks it (`primitives.py`), and both the tool
   description and `OKF_CONVENTIONS` now name the two path forms explicitly. Verified against
   the live instance: `write_file("concepts/x.md")` and `write_file("sources/x.md")` both land
   in the wiki and appear in `walk()`. Read-only trees are untouched — their tests now assert
   the on-disk file is unchanged, which is the guarantee that matters.
2. `required_tool` is satisfied by a dispatch result that is not an `error:` (`agent.py`), and
   the nudge tells the model to read the error rather than repeat the call.
3. `XWikiStore` stores a dangling target as a code span, not a link (ADR 0024 §3). Verified on
   the live page: zero clickable `.md` hrefs remain in the rendered HTML, the target is still
   visible as text, and `read` round-trips it back to a normal link so nothing is lost.
   Backslash escaping was tried first and rejected — xWiki renders the backslashes literally.
4. Surfaced while testing: `_reject_lint_shrink`'s pre-read caught only
   `FileNotFoundError`/`OSError`, so a Lint `write_file` with a traversal path raised
   `ValueError` out of the whole Operation. It now falls through to `write_file`, which owns
   path validation.

The live wiki's four dangling links were swept through `refresh_stored_links` and are no
longer clickable. They are still *dangling* — the pages they name were never written. Fix 1
means the next Ingest of those sources can actually create them, at which point the sweep
promotes the links to live URLs.

`log.md` still carries the three fabricated "Creation:" entries from 07:23. They are history
(OKF §7, append-only) and evidence of the failure; left as-is deliberately.

## Original analysis — fixes this implies (kept for the record)

1. **Close the namespace collision.** Either state the `wiki/` prefix explicitly in
   `OKF_CONVENTIONS` alongside every path example, or — cheaper and un-ignorable — have
   `_split` accept a bare bundle-relative path on `write_file` and default it to `wiki/`.
   The tool description already says "Only wiki/ paths are writable"; the conventions block
   below it teaches the opposite form four times over. One of the two has to move.
2. **Make `required_tool` mean *succeeded*.** Set the flag from the dispatch result, not the
   call. A run whose every `write_file` errored is not a finished Ingest.
3. **Stop rendering dangling links as links** (ADR 0021 amendment).

Ordered by value: (1) is the bug the user reported; (2) is why it stayed invisible; (3) is
the reason the wreckage looked like working links.
