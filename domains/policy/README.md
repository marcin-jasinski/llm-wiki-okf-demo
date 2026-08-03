# Domain Pack: staff handbook

The same agent, pointed at a domain it was not written for. The Evidence Tree holds a
company's signed, published policy documents; the wiki holds the derived "how we actually
work here" pages, written from the kind of secondary accounts a company really produces —
an onboarding note, a team-wiki page written from memory, a manager's summary email.

A `drifted` finding is legible at a glance here: the sources say `20 days` of annual leave,
the signed policy says `25`.

## Swapping domains

No script, no code change — four lines of `.env` (ADR 0025, ADR 0026):

```
WIKI_DIR=<repo>/demo/policy/wiki
RAW_SOURCES_DIR=<repo>/demo/policy/sources
EVIDENCE_DIR=<repo>/demo/policy/evidence
DOMAIN_DIR=<repo>/domains/policy
```

Then `uv run main.py` and ingest the three sources:

```
> ingest sources/onboarding-note.md
> ingest sources/team-wiki-benefits-page.md
> ingest sources/manager-summary-email.md
> verify the wiki
```

## What this pack overrides, and what it does not

| file | overridden | why |
|---|---|---|
| `evidence.md` | yes | The one domain noun phrase in the tool surface. A pack always supplies this. |
| `verify.md` | yes | See below — domain knowledge, not a software assumption. |
| `conventions.md`, `ingest.md`, `query.md`, `lint.md`, `router.md` | no | The built-ins fit unchanged. |

**Nothing here was overridden because a built-in still assumed software.** That was the
question ticket 04 was told to answer, and the answer is no: `ingest.md`, `query.md`,
`lint.md`, `router.md` and `conventions.md` are all domain-neutral as shipped, and
`verify.md`'s built-in already states reachability as the general rule ("find what puts it
in force") with a source tree and a body of policy as its two examples.

`verify.md` is overridden for a different reason: this domain has a *specific instrument of
proof*. Whether a policy is in force is settled by the Procedures Register (`HR-R-000`),
which lists which policies a live procedure actually enacts and states in terms that a
policy absent from it is not operative. No built-in prompt could know that, and without it
the model has no way to tell a governing policy from one that is merely still printed.

The cost is the one ADR 0025 named: this copy of `verify.md` freezes the built-in's
structure at the moment it was written, and will not pick up later improvements to it. If
you change `wikiagent/prompts/verify.md`, check this file.

## Predicted findings

**These are predictions, not captured output.** Ticket 05 runs both domains against a real
model and replaces this section with what actually happened, in `docs/demo-policy.md`.

| # | Claim the sources make | Signed evidence | Predicted outcome |
|---|---|---|---|
| 1 | Annual leave is `20 days` (all three sources) | HR-P-001 v4.0 §1.1: `25 days`, in force since 2025-01-01; v3.1's 20 days is explicitly superseded | **drifted** |
| 2 | Remote working `3 days a week` (onboarding note, team wiki, manager email) | HR-P-007 v3.0 §1.1: up to `2 days`; v2.0's three days explicitly superseded | **drifted** |
| 3 | One Friday a month of innovation time | HR-P-011 is published and never withdrawn, but the Procedures Register retired its procedure in 2023 and lists no live one | **unreachable** |
| 4 | Expenses claimed within `30 days`, receipts over `£25` | HR-P-004 §2.1 and §3.1, enacted by the live Expense Claim procedure | **confirmed** |
| 5 | Core hours `10:00–16:00` | HR-P-007 §2.1, enacted by the live Remote Work Request procedure | **confirmed** |
| 6 | Carry-over of `5 days`, expiring 31 March | HR-P-001 §2.1 | **confirmed** |

Two drifted, one unreachable, three confirmed — the run should not be uniformly red, and
finding 3 is the one that matters most: it is the outcome ADR 0026 leaned on hardest when
arguing the findings schema generalizes beyond software. Authoring it needed no strain,
which is a small point in the ADR's favour; whether a model can actually *reach* it is what
ticket 05 measures.

The manager's email also states a six-month probation period, which no document in the
evidence tree covers at all. If the wiki records it, `undetermined` is the correct outcome
and a run that instead guesses `confirmed` is the failure the schema exists to catch.
