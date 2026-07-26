# Research: Java code exploration tool surface

Labels: wayfinder:research
Status: closed (2026-07-26)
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

## Comments

**Resolution (2026-07-26)** — full findings:
[assets/01-code-exploration-tool-surface.md](../assets/01-code-exploration-tool-surface.md).

Measured the real `Primitives` class against a generated 25-file / 22-`.java` Spring tree
(`sources` grep root = the same `rglob` + per-line regex path a `code` root would use).

**The existing primitives suffice. No AST parser, no tree-sitter, no symbol index.** The
whole tree is ~5,838 tokens read cover to cover; answering both example questions properly
costs ~1,500–2,000. The context-blowout premise the ticket was written around does not hold
at this scale, and a Java-specific parser would make a general agent language-specific for
no measured gain.

**The premise was wrong in a more interesting way.** `grep "/api/v1/invoices"` returns
exactly **one hit** — inside `InvoiceRestClient.java`, a `@Deprecated(forRemoval = true)`
class that nothing constructs. An agent that greps the documented endpoint, finds it, and
reports "documentation accurate" is confidently wrong for ~39 tokens. Finding the documented
string is not evidence the documented behaviour exists. Two more greps (~60 tok) prove zero
injection sites and settle it as dead code — and "the endpoint survives only as unreachable
code" is a *more* damning finding than plain absence.

So the deliverable is a **prompt constraint, not a tool**: Verify must establish reachability
before accepting any documented claim as current. Handed to ticket 02.

Three concrete tool changes, only one of them required:

1. **Recursive listing — required, it is a hard blocker.** `list_dir` is one level per call;
   enumerating this tree took **41 calls** against a `MAX_ITERATIONS` of **40**. Directory
   walking alone exhausts the loop before a file is read. The same inventory is ~438 tokens
   in one call. Roughly a one-line change (`rglob` is already imported for `grep`).
2. **A result cap on `grep`** with an explicit "N more hits, narrow your pattern" notice —
   advisory. It is currently unbounded; one lazy pattern against a real tree dumps everything.
   Truncation must be announced, never silent.
3. **`read_file` offset/limit** — not needed unless ticket 04 plants a monster class. Skipped.

Also surfaced: Spring endpoint paths split across class `@RequestMapping` and method
`@GetMapping`, so no single grep yields a complete endpoint — and *absence* (there is no
`POST /api/v2/invoices`; invoices are created only by the Kafka listener) is invisible to
grep by construction. Both are prompt concerns for ticket 02.
