# Wiki conventions — Meridian Payments & Invoicing

This wiki's page kinds. OKF leaves the type taxonomy to the producer (spec §3, and
"a fixed taxonomy of concept types" is an explicit non-goal), so it is defined here.

## Page kinds

Pick the row that fits what the page is *about*, then use both its directory and its
`type:` — they always agree. Never place a page outside these directories, and never
use a `type:` that is not in this table.

| directory | `type:` | one page per | example `title:` → filename | required sections |
|---|---|---|---|---|
| `api/` | `API Endpoint` | one HTTP operation | `Create Invoice` → `create-invoice.md` | `# Request`, `# Response`, `# Errors` |
| `services/` | `Service` | one deployable service | `Invoicing Service` → `invoicing.md` | `# Responsibilities`, `# Interfaces` |
| `flows/` | `Flow` | one behaviour crossing services | `Invoice Creation on Capture` → `invoice-creation-on-capture.md` | `# Trigger`, `# Steps`, `# Failure modes` |
| `data-model/` | `Entity` | one persisted entity | `Invoice Line` → `invoice-line.md` | `# Fields`, `# Lifecycle` |
| `runbooks/` | `Playbook` | one operational procedure | `Payments On-Call Runbook` → `payments-oncall-runbook.md` | `# Symptoms`, `# Actions`, `# Alerts` |
| `incidents/` | `Incident` | one dated incident | `Invoicing Message Loss (2019-10-22)` → `invoicing-message-loss-2019-10-22.md` | `# Summary`, `# Root cause`, `# Remediation` |
| `sources/` | `Source Summary` | one ingested document | `Payments API Integration Contract` → `payments-api-integration-contract.md` | `# Claims`, `# Provenance` |

The `title:` and filename in that table are not illustrations — they are the required
shape. Copy the pattern of the row you picked.

There is no general-purpose kind. `Concept` is not a type in this wiki, and there is no
`concepts/` directory — if a page seems to need one, it is one of the seven above and the
question is which. A page describing an HTTP operation is an `API Endpoint` even when the
source document called it a concept.

Add sections beyond the required ones freely. `# Citations` belongs on every page.

## Sections

- Required sections are top-level (`#`). Do not nest one inside another — `# Errors` is
  its own section, never an `## Errors` under `# Response`.
- **Never write a placeholder.** No `TODO`, no "to be added", no empty section held open
  for later. A heading is a promise that content follows it; a `# TODO: ...` renders as a
  full-size heading and is the largest thing on the page.
- When the sources genuinely do not cover a required section, say so in one plain
  sentence under it — "The 2019 contract does not specify request or response body
  schemas." That is a real, citable fact about the sources. A TODO is a note to yourself
  and does not belong in the wiki.
- Put anything literal — an HTTP method and path, a payload, a config value, a class or
  field name — in a code span or fenced block, not in prose: `` `POST /api/v2/payments` ``.

## Titles and slugs

- `title:` names **the thing**, not the document: `Authorise Payment`, `Invoice`,
  `Payments On-Call Runbook`. It is what a reader sees as the page heading.
- **A title never contains an HTTP method, a URL, or a path.** No `POST`, `GET`, `PUT`,
  `DELETE`, no `/api/...`, no version segment. This is the rule most often got wrong, so
  check the title you are about to write against it before every `api/` page.
  - Name the operation by what it *does to what*: verb plus object, two or three words.
    `POST /api/v1/invoices` creates an invoice, so the title is `Create Invoice`.
    `GET /api/v2/payments/{id}` fetches a payment, so the title is `Fetch Payment`.
  - The method and path are facts *about* the operation, not its name. They belong in
    `# Request` as a code span: `` `POST /api/v1/invoices` ``.
  - Wrong: `title: POST /api/v1/invoices` → `post-api-v1-invoices.md`. A catalog of URLs
    is unreadable, and it sorts every endpoint under its HTTP verb.
- The filename slug is the title, lowercased and hyphenated: `authorise-payment.md`,
  `invoice.md`, `payments-oncall-runbook.md`. Hyphens only — never underscores. Derive it
  from the finished title, so a title carrying a method or path puts them in the filename
  too and the mistake becomes permanent in the page's URL.
- Do not open the body with a heading that repeats the title. The title is already
  rendered above the content; a repeated `# Authorise Payment` shows it twice. Start at
  the first required section.
- Two pages must not share a title. If a `Flow` and a `Source Summary` would both be
  "Payments On-Call Runbook", the source summary is titled for the document
  (`Payments On-Call Runbook (2019 runbook doc)`) and the playbook for the procedure.

## Granularity

One page per thing in the "one page per" column — three endpoints are three `api/` pages,
not one. Conversely, do not split one thing across pages: a retry policy belongs in the
`# Failure modes` section of the flow it governs, not in a page of its own.
