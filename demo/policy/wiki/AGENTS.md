# Wiki conventions — Northwind staff handbook

This wiki's page kinds. OKF leaves the type taxonomy to the producer (spec §3, and
"a fixed taxonomy of concept types" is an explicit non-goal), so it is defined here.

This wiki is the *derived* handbook — "how we actually work here", written from
secondary accounts. It is not the policy library: the signed documents live in the
Evidence Tree and are never copied in wholesale. A page states the position and
cites the document behind it.

## Page kinds

Pick the row that fits what the page is *about*, then use both its directory and its
`type:` — they always agree. Never place a page outside these directories, and never
use a `type:` that is not in this table.

| directory | `type:` | one page per | example `title:` → filename | required sections |
|---|---|---|---|---|
| `policies/` | `Policy` | one subject an employee has questions about | `Annual Leave` → `annual-leave.md` | `# Position`, `# Exceptions` |
| `procedures/` | `Procedure` | one thing an employee or manager DOES | `Requesting Annual Leave` → `requesting-annual-leave.md` | `# When`, `# Steps` |
| `roles/` | `Role` | one role that approves, owns or is accountable | `Line Manager` → `line-manager.md` | `# Responsibilities` |
| `sources/` | `Source Summary` | one ingested document | `Platform Team Onboarding Note` → `platform-team-onboarding-note.md` | `# Claims`, `# Provenance` |

The `title:` and filename in that table are not illustrations — they are the required
shape. Copy the pattern of the row you picked.

There is no general-purpose kind. `Concept` is not a type in this wiki — if a page seems
to need one, it is one of the four above and the question is which.

Add sections beyond the required ones freely. `# Citations` belongs on every page.

## Policy pages vs procedure pages

- A **policy** page answers "what am I entitled to / what are the rules?" — the
  allowance, the limit, the deadline, and who may vary it.
- A **procedure** page answers "how do I do it?" — the steps, the system, the approver.
- When one subject has both, they are two pages that link to each other. Do not fold the
  steps into the policy page; the steps change far more often than the entitlement does.

## Sections

- Required sections are top-level (`#`). Do not nest one inside another.
- **Never write a placeholder.** No `TODO`, no "to be added". A heading is a promise that
  content follows it.
- Where the sources do not cover a required section, say so in one plain sentence under
  it — "The onboarding note does not say who approves an exception." That is a real,
  citable fact about the sources.
- Put anything literal — a number of days, a monetary limit, a deadline, a system name —
  in a code span: `` `25 days` ``, `` `£25` ``, `` `Workday` ``. Verify checks figures,
  and a figure buried in prose is a figure nobody re-checks.

## Titles and slugs

- `title:` names **the subject**, not the document: `Annual Leave`, `Expenses`,
  `Requesting Annual Leave`. Never a document number — `HR-P-001` is a fact *about* the
  policy and belongs in `# Citations`, not in the title.
- The filename slug is the title, lowercased and hyphenated: `annual-leave.md`. Hyphens
  only, never underscores.
- A source summary is titled for the document (`Platform Team Onboarding Note`), so it
  never collides with the subject page written from it.
- Do not open the body with a heading repeating the title.

## Numbers and their provenance

Every figure on a page — days, money, deadlines, hours — is the thing this wiki most
often gets wrong, because the sources are people writing from memory. State the figure
once, in a code span, and cite the source it came from in `# Citations`. Never average,
round or reconcile two sources that disagree: write what the sources say and let Verify
settle it against the signed documents.
