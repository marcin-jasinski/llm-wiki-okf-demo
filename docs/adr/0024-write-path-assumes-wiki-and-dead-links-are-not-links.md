# `write_file` assumes `wiki/`, a required tool must SUCCEED, and a dead link is stored as text (amends 0021)

A live Ingest run against the demo instance narrated six created pages and created none.
[ADR 0021](0021-stored-link-integrity.md) had already met this failure mode and attributed it
to "a model that narrated four page creations and performed one", treating it as an
unavoidable property of weak models that the system should *report* around. It is not. The
model called `write_file` every time; the sandbox rejected every call; nothing stopped the
run; and the link machinery then published the wreckage as clickable links.

Three defects, one per layer.

## 1. Two path vocabularies, and the prompt teaches the wrong one

`write_file` takes a *virtual tool path* rooted at `wiki/`, `sources/` or `code/`
(ADR 0011's sandbox). `OKF_CONVENTIONS` teaches *bundle-relative* paths and spends four
bullets on them — `[title](/path/page.md)`, "place pages in a subdirectory named for their
kind (e.g. `services/`, `runbooks/`, `sources/`)" — without ever saying the tool argument
needs the `wiki/` root. So the model passes the form the prompt taught it.

`sources/` is the worst case and it is in the prompt by name: simultaneously an OKF
subdirectory kind *and* a read-only sandbox root. `write_file("sources/x.md")` did not even
produce the corrective "path must start with wiki/" — it produced "write_file is only allowed
inside wiki/", which reads as *source summaries may not be written at all*.

**`write_file` now assumes `wiki/` when the path does not already start with it.** Writes are
only ever legal under `wiki/`, so a missing or read-only root is unambiguous — no information
is lost by assuming, and there is no path a caller could mean instead. The tool description
and `OKF_CONVENTIONS` also now name both forms explicitly, but the prompt is the belt and the
default is the braces: the observed run ignored six explicit `error:` results across three
Ingests, so this could not be left to instruction. The returned string is the *normalized*
path (`wrote wiki/services/payments.md`), which teaches the correct form on every success.

The read-only trees are untouched by this. The redirect writes *into* the wiki
(`wiki/sources/x.md`), never to `RAW_SOURCES_DIR` or `CODE_DIR`; the tests for those roots now
assert the on-disk file is unchanged rather than asserting an error was raised, which is the
guarantee that actually matters. Traversal is unaffected — `..` is still rejected after the
prefix is applied.

Deliberately *not* done: making `read_file`/`list_dir`/`grep` assume a root. There the three
trees are all legal and a bare path is genuinely ambiguous; the error is correct and the model
recovers from it.

## 2. `required_tool` was satisfied by the attempt, not the result

The guard added for "model narrates instead of calling" (commit `6b34456`) set
`required_tool_called = True` on the tool *name* appearing in `tool_calls`, before dispatch and
regardless of outcome. A model that calls `write_file`, gets an error, and closes with a
success report is the same phantom-page failure arriving through a rejected call instead of no
call — and it sailed straight through.

The flag is now set from the dispatch *result*, using `_dispatch`'s uniform `error: ` prefix.
The nudge also changed from "you did not call it" to "no call has succeeded yet — read the
error and fix the arguments rather than repeating them", since the model may well have called
it three times.

This is the layer that made the bug invisible for a week. Ticket 14's mechanical `wrote:` line
in `log.md` had been recording the truth all along — the run in question produced an entry
with *no* `wrote:` line under six lines of confident prose — and `_dangling_note` had been
naming every resulting dead link after every Operation. Both reports were correct, and both
were ignored, because nothing failed.

## 3. "Inert, which is honest" is false in a browser

ADR 0021 §1 stopped promoting a link whose target the bundle does not hold, leaving it a plain
`.md` href on the grounds that this is "dead if clicked, but honestly dead". Checked against
the live renderer, it is not honestly dead:

```
stored:    ](/services/payments-service.md)
rendered:  <a href="/services/payments-service.md">Payments Service</a>
clicked:   404
```

A root-absolute `.md` href resolves against the xWiki *web root*. It is a live, clickable
link to nothing, indistinguishable from a working one until someone clicks it — precisely the
outcome ADR 0021 set out to prevent, reached from the other side. Not promoting it fixed the
*URL laundering* and left the *link laundering* in place.

`XWikiStore.write` now keeps a dangling link's **label as ordinary visible text** and carries
the target in HTML comments either side of it:

```
<!--okf-link:/services/payments-service.md-->Payments Service<!--/okf-link-->
```

xWiki's markdown passes a comment straight through into the rendered HTML, where a browser
shows nothing — verified in paragraph, list-item and table-cell context. So the sentence reads
normally ("See general Payments API error semantics."), no `<a>` is emitted, and `read`
reconstructs the link exactly. Every layer above the store still sees an ordinary
bundle-relative link, `refresh_stored_links` still round-trips a page byte-for-byte, and a
target written later is promoted to a real live link on the next sweep. OKF §5.3's
forward-reference survives intact — still recorded, still reported by `_dangling_note`, still
never auto-removed.

Reversibility is not optional here, which rules out simply dropping the link: `_dangling_note`
sources its report from `store.read`, so a de-link that cannot be reversed would silence the
very report that tells a human a phantom page was narrated.

Three forms were tried and rejected first. **Backslash escaping** (`\[label\](href)`): xWiki's
markdown/1.2 renders the backslashes literally instead of consuming them. **Promoting the link
anyway** and letting xWiki show its own "page does not exist" screen: markdown emits it as an
external link, so xWiki gives it no red-link treatment (confirmed against relative, dotted,
`doc:`-scheme and absolute hrefs — all render as `wikiexternallink`) and the click still 404s.
**A code span** (`` `[label](/path.md)` ``): correct but reader-hostile — it puts raw markdown
syntax on the page, which reads as a broken link rather than a not-yet-written one. That was
this ADR's first implementation and it was reported as a bug within the hour.

This needs a whole-link regex, which `LINK_RE` cannot provide: it starts at `](` and so cannot
see the label, and adding a capture group would break the two callers that rely on
`LINK_RE.findall` yielding bare href strings. `okf.MD_LINK_RE` is the whole-link form, used
only here. It matches the closing `)` and any fragment, so `XWikiStore` is exempt from ADR
0021 §3's "emit `](<new href>` with no closing paren" contract — that contract still binds
the `LINK_RE.sub` callers (`LocalStore`, ADR 0015's answer renderer).

`LocalStore` is deliberately left alone: its stored form is a true relative path, which is
inert in an editor rather than a live link to the wrong place, and the demo runs on xWiki.
Give it the same treatment if a rendered local bundle ever ships.

## Consequences

The three fixes are layered, not alternatives: (1) stops the wreckage being created, (2) stops
a run that created it from reporting success, (3) stops what already exists from looking like
working links. The dangling links in the demo wiki are downstream of (1) — the pages their
targets name were narrated and never written — so fixing the path bug is what makes them
resolve, not any change to the link machinery.

An unrelated latent crash surfaced while testing (2): `_reject_lint_shrink` pre-reads the old
page to compare lengths and caught only `FileNotFoundError`/`OSError`, so a Lint `write_file`
with a traversal path raised `ValueError` out of the whole Operation instead of returning an
`error:` result. That read is a best-effort "is there an old version?", never a path check;
it now falls through to `write_file`, which owns path validation.
