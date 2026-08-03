# Task: `code/` becomes `evidence/`

Labels: wayfinder:task, ready-for-agent
Status: closed
Blocked-by: issues/01 (the prompt text lands in files first, so this edits files not constants)
Map: ../MAP.md

## Goal

Rename the third virtual root and its setting throughout, and re-word Verify's prompt and the
findings definitions so neither asserts the domain is software. Design settled in
**[ADR 0026](../../../docs/adr/0026-evidence-tree.md)**.

## Scope

**The token.** `ROOTS = ("wiki", "sources", "code")` → `("wiki", "sources", "evidence")`
(`primitives.py:24`), plus `READ_ONLY_ROOTS`, `_local_dir`, the `grep` root enum in
`TOOL_SPECS`, and the four tool descriptions that name `code/`. `ROOTS` stays a literal tuple
and `TOOL_SPECS` stays a module constant — a per-pack token was explicitly ruled out.

**The setting.** `CODE_DIR` → `EVIDENCE_DIR`, **accepting the old name as a synonym** — one
`or` in `load_settings`. A rename that silently disables Verify in an existing `.env` is worse
than a redundant setting. `Settings.code_dir` and `Primitives.code_dir` rename too; note
`okf.apply_findings(..., code_dir=...)` and `okf._code_excerpt` take it as a keyword.

**The prompts.** `verify.md` and `evidence.md` (both from ticket 01) get re-worded so
"the code" becomes "the evidence", and step 3's reachability method is stated as the general
rule with code as its example — the method (*prove it is in force, do not settle for finding
the string*) is what generalizes.

**The schema is renamed nowhere.** `OUTCOMES`, `_OUTCOME_STATUS`, `SUPERSEDING`,
`_CITED_OUTCOMES`, `found_at`, `reachable_from` all keep their identifiers. Only their
documented meaning widens: `unreachable` = present in the evidence but not in force;
`reachable_from` = what proves it in force. Update the docstrings and `verify.md`, touch no
keys — every already-applied `# Verification` section depends on them.

## Constraints

- **Nothing about the tree's contract changes**: still local disk, still never pluggable,
  still read-only enforced in the primitive layer rather than by convention (ADR 0018).
- `git_head` needs no change — it already returns `"unknown"` outside a repo, and ADR 0018
  already calls that a legitimate stamp. Confirm a non-git evidence tree verifies cleanly;
  do not add a branch for it.
- **Watch `_code_excerpt`.** It slices a `±3` line window from a cited file. Against an
  evidence tree of prose documents that still works and is arguably better — but check what
  it does with a `.docx` in the evidence tree, since `_read_local`'s conversion is a
  `Primitives` method and `_code_excerpt` reads the path directly.
- Update ADR 0018's own text? **No** — ADRs are a record of what was decided when. ADR 0026
  amends it and says so; leave 0018 alone.

## Deliverable

- The rename across `primitives.py`, `config.py`, `agent.py`, `okf.py`, `.env.example`,
  `README.md`, `CONTEXT.md` cross-references, and the demo scripts.
- `tests/` updated; `tests/test_primitives.py` sandbox cases should cover both that
  `evidence/` is read-only and that a write to it is rejected with a useful message.
- One test that `CODE_DIR` alone still configures the tree.
