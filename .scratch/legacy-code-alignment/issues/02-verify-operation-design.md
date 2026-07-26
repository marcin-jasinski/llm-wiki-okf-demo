# Grilling: Verify Operation design

Labels: wayfinder:grilling
Status: needs-triage
Blocked-by: 01-code-exploration-tool-surface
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

Also update `CONTEXT.md` (the "Operation" entry says *three*, and the README says "exactly
three"). Use /grilling and /domain-modeling.
