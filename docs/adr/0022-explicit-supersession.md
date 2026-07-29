# Explicit supersession: a distinct heading tag plus two-directional flat pointers, written by a gated Ingest tool

The user rejected "let the code adjudicate" (both claims on the page, Verify picks a winner)
as too subtle on stage. A 2024 document correcting a 2019 claim must be a signal the wiki
*states*, not one the reader has to infer from two disagreeing sections.

## Granularity: claim-level, reusing ADR 0019's heading-prefix mechanism

[ADR 0019](0019-okf-drift-schema.md) already has a claim-level marking mechanism: a finding
names a `section`, and the deterministic apply step prefixes that heading. Supersession reuses
the same string-substitution mechanism — but not the same tag. `[DEPRECATED]` means "Verify
found the code contradicts this"; supersession means "a newer document corrects this." The two
are independent facts that can both land on the same heading (the 2024 doc's correction and
Verify's code reading can — and here, deliberately do — agree on the same claim), so collapsing
them into one bracket would reintroduce exactly the subtlety the user rejected, one level down.
Supersession therefore gets its own prefix, `[SUPERSEDED] `, applied the same way: a pure string
substitution on an exact heading match, original prose untouched.

## Frontmatter: two flat scalars, one per direction

```yaml
superseded_by: services/payments-invoicing-correction-2024.md   # on the OLD page
```
```yaml
supersedes: services/payments-invoicing-integration-design.md   # on the NEW page
```

Both are bundle-relative page paths, both flat scalars — no nested record, honoring ADR 0019's
constraint that `clean_frontmatter` silently mangles indentation. The "which claim, which date"
detail lives in the heading's prose explanation, not in frontmatter; frontmatter only carries
the fact that a relationship exists and where to follow it. Two-directional rather than one:
ticket 10's cross-document question needs to be answerable by starting from either page, and
the second write costs nothing extra in schema complexity, only one more write per Operation.

## Orthogonal to `status`, not a fifth value

`status` stays exactly what ADR 0018/0019 defined: a Verify-only, worst-wins signal about
code-vs-doc drift. Supersession does not participate in that ranking. A page can be `active`
and superseded, or `drift_detected` and not superseded — the two axes never collapse, and
neither Operation has to reason about the other's field. Folding `superseded` into `status`
was rejected: worst-wins would have to define what wins when both are true, and `status` would
stop meaning one thing depending on which Operation wrote it last.

## Ownership: Ingest detects, a structured tool + deterministic apply writes

Ingest is the one reading the new document and already free to update existing pages, so
detection — "this new doc corrects that old page/section" — is a model judgment made during
Ingest's normal read of `index.md` and related pages, the same prompt flow it already runs.

The write does **not** happen through a freehand `write_file` on the old page. That is exactly
the "model surgically rewrites an existing page" failure [ADR 0018](0018-verify-operation.md)
rejected for Verify. Instead, Ingest gains a new structured tool:

```
record_supersession(old_page: str, section: str, new_page: str)
```

args only, no prose. A deterministic function — a sibling to `okf.apply_findings` — applies it:
prefixes the named heading `[SUPERSEDED] `, writes `superseded_by` on `old_page` and
`supersedes` on `new_page`. The model still authors the new page's content normally via
`write_file`; only the edit to the *existing, already-published* page is mechanical.

## Gated, unlike every other Ingest write

Ingest writes land unguarded today — there is no REPL confirmation step for it, unlike Query
(`file_last_answer`) and Verify (`apply_pending_records`), both gated by a deterministic y/n
prompt. `record_supersession` breaks that pattern deliberately: it is the first time Ingest
structurally edits a page the audience has already seen and trusted, detection is a model
judgment about *which* existing page/heading to touch, and this runs live, once, on a document
the model has never seen. The call is queued the same way Verify's findings are — a
`pending_supersessions` list on the Router — and only lands when the human confirms. Every
other Ingest write (new pages, cross-links, `index.md` entries) stays unguarded; only the edit
to an existing page's structure gets the gate.

## Provenance: no new schema

`source_docs` (ADR 0019) is already generic — the `INGEST_PROMPT` transcribes whatever
provenance block a source states, SVN or otherwise. A 2024 doc that states a commit SHA and
repo URL in its own text is transcribed into the same flat list, just a git-shaped string
instead of an `svn://` one:

```yaml
source_docs:
  - "git a1b2c3d — github.com/meridian/payments-invoicing@a1b2c3d — M. Osei, 2024-06-03"
```

## What the 2024 doc corrects

The 2024 doc's only job is superseding claim 1 from the existing corpus (the "Invoice
creation" section: *"Payments creates an invoice by calling `POST /api/v1/invoices`
synchronously"*) — the same claim Verify already independently reports `drifted` against
`PaymentService.capture`'s Kafka publish. It introduces no new claim of its own. Chosen so the
audience sees two independent signals — a human-authored correction and the agent's own code
reading — converge on the same answer, rather than diluting the one new capability this map
adds with a second, unrelated claim.

## Consequences

Ticket 07 builds `record_supersession`, its deterministic apply function, and the REPL gate.
Ticket 05 authors the 2024 doc against this: markdown, git-shaped provenance block, targeting
the "Invoice creation" heading by name. Ticket 06/08 (index badges) must decide how — or
whether — the catalog surfaces the orthogonal `superseded_by`/`supersedes` fact; this ADR only
fixes that it is orthogonal, not how it renders.

Rejected: a fourth `status` value; reusing `[DEPRECATED]` for both signals; one-directional
frontmatter; landing the write unguarded like other Ingest writes; a new provenance frontmatter
shape for git-era sources.
