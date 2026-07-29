# Grilling: Verify Operation design

Labels: wayfinder:grilling
Status: closed (2026-07-26)
Blocked-by: — (01-code-exploration-tool-surface closed 2026-07-26)
Map: ../MAP.md

## Question

Design the fourth Operation, **Verify**, and record it as an ADR (next free: 0018).

- **Signature.** What does it take — one concept page, a subtree, the whole wiki? What
  identifies the code under test, and does the caller pass a commit/ref or does Verify read
  whatever is on disk?
- **Sandbox root.** The primitives currently route two virtual trees (`wiki/`, `sources/`).
  Verify needs a third, read-only **code root** — new config key, new virtual prefix, and
  `write_file` must remain impossible there (same enforcement as `sources/`).
- **Writes or reports?** Does Verify write drift markers into the wiki directly (Lint-style
  self-healing), or produce a report a human accepts before anything is written? How does
  ADR 0006's human gate apply, and does the xWiki backend's review story (ADR 0013) still hold?
- **Tool surface.** Which primitives Verify gets, plus whatever ticket 01 concluded.
- **Exposure.** Router tool + MCP server tool, like the other three (ADR 0005, ADR 0008) —
  confirm, and settle what natural language triggers it.
- **Failure shape.** What does Verify do when it cannot find the code, cannot decide, or
  finds the doc under-specified rather than wrong? "No drift" and "cannot tell" must not
  collapse into the same output — the audit story depends on that distinction.

**Inputs from [Research: Java code exploration tool surface](01-code-exploration-tool-surface.md)
(closed 2026-07-26) — settle these here:**

- **Reachability is mandatory, and it is the core of the design.** Measured: grepping the
  documented endpoint `/api/v1/invoices` returns one confirming hit, inside a
  `@Deprecated(forRemoval = true)` class nothing constructs. Verify must be required to prove
  a documented claim is *reachable* before accepting it as current — finding the string is
  not evidence the behaviour exists. How is that enforced — prompt instruction, a required
  step in the output schema, or a second pass?
- **A fourth outcome: *present but unreachable*.** Neither "doc is right" nor "doc is wrong".
  Does the schema carry it, and how does ticket 03 render it on the page? It is arguably the
  most interesting state the demo shows.
- **Absence is invisible to grep.** "There is no `POST /api/v2/invoices`" cannot be grepped
  for; it needs a controller to be read and reasoned about. How does Verify handle claims
  that must be disproved rather than found?
- **Tool surface: no AST parser, no symbol index** — measured as unnecessary at this scale.
  Existing primitives plus a recursive listing (required: `list_dir` is one level per call
  and enumerating a Spring tree took 41 calls against `MAX_ITERATIONS` 40) and an advisory
  `grep` result cap. Confirm, and decide whether the code root's tools differ at all from
  the wiki's.

Also update `CONTEXT.md` (the "Operation" entry says *three*, and the README says "exactly
three"). Use /grilling and /domain-modeling.

## Comments

**Resolution (2026-07-26)** — recorded as
[ADR 0018](../../../docs/adr/0018-verify-operation.md); `CONTEXT.md` updated with four new
entries (Operation now says *four*, plus Code Root, Finding, Reachability).

Decisions, from a grilling session:

- **Fourth Operation**, exposed to Router and MCP like the other three. Not folded into
  Ingest, not an extension of Lint (ADR 0007 stands).
- **Third virtual root `code/`**, configured as `CODE_DIR`, read-only, enforced in the
  primitive layer like `sources/`. Never pluggable — always local disk, even on the xWiki
  backend.
- **Read-only Operation + deterministic apply.** Verify runs without `write_file` (the same
  way Query is read-only — by omitting the tool, not by asking nicely). It returns a
  structured drift record; a separate deterministic `y/n` step applies it, reusing ADR 0014's
  answer-filing shape. Rejected Lint-style self-healing: it puts the model in charge of
  rewriting existing pages, which the okf-demo walkthrough found it does badly.
- **One page per call**, with a deterministic loop for "verify everything". This is a budget
  decision: exploring a Spring tree can eat the whole `MAX_ITERATIONS` allowance, so a shared
  budget across N pages would exhaust mid-run and report *no drift found* — a silent false
  negative, the worst failure an audit tool can have.
- **Reachability enforced by the output schema**, not the prompt: every finding carries a
  "found at" citation and a separate "reachable from" citation, or an explicit statement that
  no call site exists.
- **Four outcomes**: `confirmed` / `drifted` / `unreachable` / `undetermined`. `confirmed` vs
  `undetermined` is the pair that matters — an audit tool reporting "no drift" when it means
  "I could not tell" is worse than no tool.
- **Commit stamp read deterministically from `.git/HEAD`** in Python — no git binary, no
  subprocess, not an LLM tool. ADR 0018 clarifies that ADR 0004 forbids *mutating* git, and a
  revision read is a file read. Unknown stamp if the code root is not a repo; Verify still runs.
- **Tool surface unchanged** (`read_file`, `list_dir`, `grep`), plus ticket 01's two primitive
  changes (recursive `list_dir`, announced `grep` cap).

**Constraint handed to [Grilling: OKF drift & provenance schema](03-okf-drift-schema.md):**
because apply is deterministic, the drift representation must be **mechanically applicable** —
frontmatter keys plus an appended callout block — not free-form prose edits. It also has to
render all four outcomes, `unreachable` included.
