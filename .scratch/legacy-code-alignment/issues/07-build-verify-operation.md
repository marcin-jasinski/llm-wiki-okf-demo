# Task: build the Verify Operation

Labels: wayfinder:task
Status: needs-triage
Blocked-by: 02-verify-operation-design, 03-okf-drift-schema
Map: ../MAP.md

## Question

Implement Verify as designed in ticket 02, writing the drift representation designed in
ticket 03.

- The read-only code sandbox root: config, virtual path routing, and a test proving
  `write_file` cannot reach it (mirror the existing `sources/` enforcement tests).
- The Operation itself in `wikiagent/agent.py` (or its own module if that file is already
  carrying enough), its prompt, and its inner tool loop.
- Router exposure + MCP server exposure, matching the other three Operations.
- Whatever exploration tool ticket 01 concluded was needed, if any.
- `MAX_ITERATIONS` headroom — Lint already needed 25→40; code exploration is likely worse.
- Tests per /tdd: drift found, no drift (the control case must stay quiet), cannot-tell,
  code root missing. Mypy clean, matching the existing bar.

Live-model verification is ticket 08's job, not this one.
