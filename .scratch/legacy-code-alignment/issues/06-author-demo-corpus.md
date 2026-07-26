# Task: author the demo corpus — legacy .docx + buildable Spring tree

Labels: wayfinder:task
Status: needs-triage
Blocked-by: 04-demo-scenario-content-design
Map: ../MAP.md

## Question

Build the content ticket 04 designed.

- **Legacy docs**: real `.docx` files under a new demo directory (alongside
  `demo/sources.baseline/`, following the existing baseline/reset convention so
  `scripts/reset_sources.py` keeps working — extend it if the new scenario needs its own
  reset). Written to look like 2019 Word output: heading styles, an endpoint table, an author
  and revision block carrying the SVN provenance. Generate them from a checked-in script so
  they are reproducible and reviewable in diffs, rather than hand-made binaries.
- **Java tree**: the Payments + Invoicing services under `demo/code/`, with a `pom.xml` that
  actually compiles. Every drift from ticket 04 planted exactly where the design says,
  including the control case that must *not* trigger a drift finding.
- Confirm the tree compiles once (`mvn -q compile`) and note the JDK/Maven versions used.
- Keep it readable: a reviewer should be able to see the planted drift in five minutes.

Blocks the walkthrough (ticket 08).
