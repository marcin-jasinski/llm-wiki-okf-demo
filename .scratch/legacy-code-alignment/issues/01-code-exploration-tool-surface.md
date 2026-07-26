# Research: Java code exploration tool surface

Labels: wayfinder:research
Status: in-progress (claimed 2026-07-26, agent session)
Blocked-by: —
Map: ../MAP.md

## Question

Can the agent inspect a Spring/Maven Java tree well enough to verify documentation claims
using **only the existing file primitives** (`read_file`, `list_dir`, `grep`), or does Verify
need a new deterministic exploration tool (symbol/outline extraction, a Java AST or
tree-sitter pass, an annotation index)?

Answer concretely, against a representative tree of the size ticket 04 will design
(~15–25 files, controllers, services, Kafka producers/consumers, DTOs):

- What sequence of primitive calls actually finds "is there a controller serving
  `/api/v1/invoices`?" and "what publishes `InvoiceRequestedEvent`?", and how many tokens
  does that burn?
- Where does the naive approach fall down — whole-file reads of large classes, grep hits
  with no structural context, `@RequestMapping` paths split across class+method annotations?
- If a new tool is warranted, what is the smallest one that pays for itself, and does it stay
  language-agnostic enough not to become a Java-only wart in a general agent?

Deliver a markdown summary as a linked asset under `../assets/`. This blocks the Verify
design (ticket 02), whose tool surface depends on the answer.
