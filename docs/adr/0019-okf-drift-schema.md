# Drift lives on the concept page: flat frontmatter plus a replaceable Verification section

A page that has been checked against code carries its own trust state, in place. Rejected putting findings on a separate dated report page linked from the concept: it puts the warning one click away from the claim, which is precisely the failure this demo exists to show. `log.md` already gives the run-by-run history, so nothing is lost by keeping the page itself authoritative.

## Frontmatter

Four keys are added to the normal OKF concept frontmatter. OKF v0.1 §9 treats unknown additional keys as conformant, so this is a local extension, not a spec violation:

```yaml
type: Concept
title: Payments → Invoicing integration
description: How a captured payment becomes an invoice.
timestamp: 2026-07-26T14:02:11Z
status: drift_detected
verified_at: 2026-07-26T14:02:11Z
verified_against: 3f9a1c2e8b
source_docs:
  - "svn://svn.meridian.internal/arch/payments/integration-design.doc@r4821 — J. Kowalski, 2019-03-14"
```

**Everything stays flat scalars and lists.** `okf.clean_frontmatter` strips leading indentation from every frontmatter line (it assumes indentation is always LLM noise, which holds for the existing conventions), so a nested mapping would be silently flattened into invalid YAML. `source_docs` is therefore a list of strings carrying the SVN provenance inline, not a list of objects. This is a real constraint of the implementation, not a style preference.

`status` is one of:

- `active` — every finding confirmed.
- `drift_detected` — any finding is `drifted` or `unreachable`.
- `unverified` — never checked, or every finding is `undetermined`.
- `deprecated` — **only ever set by a human.**

Status is **worst-wins**: one bad finding is never masked by good ones. An audit tool that averages its findings is an audit tool that hides them. This resolves the mixed case the same way — four `confirmed` findings and one `undetermined` make the page `unverified`, not `active`, because "mostly checked" is not checked.

**Verify never sets `deprecated`.** Retiring a concept is a decision about intent, and code evidence cannot see "this is documented for the migration team." Verify reports that a claim no longer matches the code; a human decides the concept is over. An agent permitted to auto-deprecate will eventually retire something load-bearing, and the blast radius of that is worse than the cost of a human keystroke.

## The Verification section

Appended to the body, and **replaced wholesale on every re-verify** — found by its `# Verification` heading and rewritten to the end of the section, so pages do not accumulate a sediment of stale reports. This is a pure string operation, which is what ADR 0018's deterministic apply requires:

```markdown
# Verification

Verified **2026-07-26** against `code/` at commit `3f9a1c2e8b`. Page status: **drift_detected**.

- **drifted** — "Payments creates an invoice by calling `POST /api/v1/invoices` synchronously."
  - documented behaviour found at: `payments/src/main/java/com/meridian/payments/legacy/InvoiceRestClient.java:19`
  - reachable from: **nothing** — the declaring class is `@Deprecated(since = "2.0", forRemoval = true)` and has no call sites
  - what the code does instead: `PaymentService` publishes `InvoiceRequestedEvent` at `payments/src/main/java/com/meridian/payments/service/PaymentService.java:59`, consumed at `invoicing/src/main/java/com/meridian/invoicing/messaging/InvoiceRequestedListener.java:26`
  - supersedes section: "Invoice creation"
```

One bullet block per finding, not a table: citation text is long and wraps badly in table cells, and bulleted markdown is guaranteed to render identically on the local mirror and on xWiki's CommonMark, where table support is an extension we have not verified. (Ticket 08's live run should confirm; a table is a cosmetic upgrade if it renders.)

The two citations are mandatory and separate — *found at* and *reachable from* — because that pair is the entire audit trail, and their divergence is what makes `unreachable` legible: the documented string is right there, and it still is not how the system works.

## Body marking

A finding may name the section it concerns; apply prefixes that heading with `[DEPRECATED] ` — a pure string substitution on an exact heading match. This requires one extra field on ADR 0018's finding schema (which section this finding concerns), and it is optional: a finding that names no section only appears in the Verification block.

**Original prose is never rewritten, reworded, or deleted.** The superseded claim stays on the page verbatim, under a `[DEPRECATED]`-prefixed heading, with the Verification section explaining what replaced it. Keeping it is the point: a chunk retriever would surface that same paragraph undecorated and present it as current, and the demo's contrast depends on the reader seeing the old claim *and* its refutation together. Rejected strikethrough or an inline callout beside the sentence: locating the exact sentence is a judgment call, not a string operation, and would reopen ADR 0018.

## Links, catalog, and log

- The Verification section's "what the code does instead" cross-links the successor concept page with a normal bundle-relative OKF link, so `LINK_RE` sees it and Lint counts it as a real cross-reference.
- The source doc's own summary page (written by Ingest under `sources/`) is linked from the concept page as usual; `source_docs` in frontmatter carries the raw provenance string for audit.
- **A `drift_detected` page keeps its `index.md` entry.** Hiding a page because it is stale is the drift-concealment failure in a different costume; the catalog lists it, and the page says why it is not to be trusted.
- Verify appends one `log.md` line per run via `append_log`, e.g. `Verification: services/payments-invoicing.md — drift_detected (1 drifted, 1 unreachable, 2 confirmed) against 3f9a1c2e8b`.

## Round-tripping

Adding keys and an appended section leaves conformance untouched (`okf.check_page` requires only parseable frontmatter with a non-empty `type`). `XWikiStore` already rewrites the whole frontmatter block to a fenced `yaml` block on write and back on read (ADR 0016), so these keys need no backend-specific handling — Verify and the apply step see the plain `---` form on both backends. Lint's shrink-guard does not apply: deterministic apply writes through the store directly, not through Lint's dispatch.
