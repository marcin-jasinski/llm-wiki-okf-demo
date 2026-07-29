# Grilling: OKF drift & provenance schema

Labels: wayfinder:grilling
Status: closed (2026-07-26)
Blocked-by: —
Map: ../MAP.md

## Question

How is drift represented on the page, in OKF, such that a reader (human or LLM) cannot
mistake a superseded claim for a live one? Record as an ADR (next free: 0018/0019).

- **Frontmatter.** Which keys: page `status` (`active` / `deprecated` / `drift_detected`),
  the commit last verified against, the originating source doc(s) with SVN provenance
  (`svn://…/design.doc r4821`, author, 2019 date), a verified-at timestamp. Exact key names
  and value shapes. OKF permits unknown additional keys, so this is a design choice — but it
  should read as if it could become a spec extension, not as ad-hoc junk.
- **Body conventions.** How a superseded section is marked (`[DEPRECATED]` heading prefix?
  a callout block? both), what the drift callout says, and crucially **what evidence it
  carries**: the code path and line range that contradicts the doc, and the claim it
  contradicts. This is the audit-ready payload the whole demo rests on.
- **Old vs new.** Does the superseded claim stay on the page (struck through, marked) or move
  to a history section? Keeping it is what makes the demo's point — a chunk retriever would
  surface it undecorated — but it must be unmistakably dead.
- **Graph.** Which cross-links a drift record emits (`[[…]]` to the ADR, to the successor
  concept page, to the source doc page), and whether a deprecated concept stays in `index.md`.
- **`log.md`.** What Verify appends, and in what form.

Check it round-trips: the resulting pages must still pass the existing Lint conformance scan
and render correctly on xWiki (ADRs 0012, 0016, 0017). Use /grilling and /domain-modeling.

**Constraints from [Grilling: Verify Operation design](02-verify-operation-design.md)
(closed 2026-07-26, [ADR 0018](../../../docs/adr/0018-verify-operation.md)):**

- **The representation must be mechanically applicable.** Verify is read-only; its findings
  are applied by a deterministic non-LLM step behind a `y/n` prompt. So drift must express
  itself as frontmatter key changes plus an appended block — something Python can apply
  without judgment. A schema requiring prose to be rewritten in place cannot be applied and
  would force ADR 0018 to be reopened.
- **Four outcomes must render**, not three: `confirmed`, `drifted`, `unreachable`,
  `undetermined`. `unreachable` (documented thing exists but nothing calls it) is the demo's
  most interesting state and needs a visibly distinct treatment from `drifted`.
- **Every finding carries two citations** — "found at `file:line`" and "reachable from
  `file:line`" (or an explicit no-call-site statement). The page representation has to
  carry both, since that pair *is* the audit trail.
- **A commit stamp** read from the code root's git HEAD, or the literal unknown case.

## Comments

**Resolution (2026-07-26)** — recorded as
[ADR 0019](../../../docs/adr/0019-okf-drift-schema.md). `CONTEXT.md` gained a
**Verification Section** entry; [ADR 0018](../../../docs/adr/0018-verify-operation.md) amended
with one extra optional finding field (which section the finding concerns).

- **Drift lives on the concept page**, not a separate report page — the warning belongs next
  to the claim, and `log.md` already carries run history.
- **Four frontmatter keys**: `status`, `verified_at`, `verified_against` (commit),
  `source_docs` (SVN provenance). Legal under OKF §9's unknown-additional-keys rule.
- **Everything stays flat scalars and lists.** `okf.clean_frontmatter` strips leading
  indentation from every frontmatter line, so a nested mapping would be silently flattened
  into invalid YAML. `source_docs` is a list of provenance *strings*, not objects. This is an
  implementation constraint discovered while resolving, not a style choice — worth knowing
  before anyone designs richer metadata.
- **`status` is worst-wins**: `active` (all confirmed) / `drift_detected` (any drifted or
  unreachable) / `unverified` (none checked, or all undetermined). One bad finding is never
  masked by good ones.
- **Verify never sets `deprecated`** — that stays a human judgment. Code evidence cannot see
  "this is documented for the migration team," and an agent allowed to auto-retire pages will
  eventually retire something load-bearing.
- **A `# Verification` section**, replaced wholesale on each re-verify (found by heading,
  rewritten to end of section) so pages do not accumulate stale reports. One bullet block per
  finding, carrying both mandatory citations. Bullets not a table: xWiki CommonMark table
  support is unverified, and long citations wrap badly in cells — ticket 08 can upgrade to a
  table if the live run shows it renders.
- **Original prose is never rewritten.** The stale claim stays verbatim under a
  `[DEPRECATED] `-prefixed heading (a pure string substitution on an exact heading match).
  Keeping it is the demo's whole contrast: a chunk retriever surfaces that same paragraph
  undecorated and presents it as current.
- **A `drift_detected` page keeps its `index.md` entry** — hiding stale pages is
  drift-concealment in a different costume.
