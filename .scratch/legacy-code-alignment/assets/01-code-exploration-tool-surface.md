# Java code exploration: measured, not guessed

Research asset for [Research: Java code exploration tool surface](../issues/01-code-exploration-tool-surface.md).

## Method

Generated a representative Payments + Invoicing Spring tree — 25 files (22 `.java`),
24,687 chars, two Maven modules, deep `com.meridian.*` packages, JPA entities, a Kafka
producer/listener pair, tests, and a **deprecated-but-still-present** `InvoiceRestClient`
holding `/api/v1/invoices`. Then ran the **real `Primitives` class** against it, pointing
`sources_dir` at the tree: the `sources` grep root uses `rglob` + per-line regex, which is
exactly the code path a read-only `code` root would take. So these are measurements of the
shipping implementation, not a model of it.

Token figures are `chars / 4`, a heuristic. Java tokenizes worse than prose, so treat them
as a floor.

Generator and measurement scripts: session scratchpad (`gen_tree.py`, `measure.py`).
They are throwaway; ticket 04 owns the real content design.

## Headline: context is not the problem. Being wrong is.

The entire 22-file tree is **~5,838 tokens** if read cover to cover. The context-window
worry the ticket was written around does not exist at demo scale — a frontier model can
hold the whole codebase and still have room for the wiki.

The actual danger is the opposite of what was expected, and it is severe:

```
grep "/api/v1/invoices"  ->  1 hit
  payments/.../legacy/InvoiceRestClient.java:19:
      private static final String INVOICE_ENDPOINT = "/api/v1/invoices";
```

**One hit, and it confirms the legacy documentation.** An agent that greps for the
documented endpoint, finds it, and reports "documentation is accurate" has reached the
wrong answer cheaply and confidently. The class is `@Deprecated(forRemoval = true)`,
nothing constructs it, and the live path publishes Kafka events instead — but none of that
is visible from the hit.

This is precisely the failure mode the demo exists to pin on vector RAG. Grep-only Verify
walks into it too. **The fix is not a better tool; it is a mandatory reachability step.**

## Reachability is cheap, and it settles the question

```
grep "InvoiceRestClient"  ->  3 hits, all inside InvoiceRestClient.java itself
                              (declaration, logger, constructor)
                          ->  zero injection sites, zero constructions
                          ->  dead code
```

Two greps, ~60 tokens, and the claim flips from "documented behaviour confirmed" to
"documented behaviour survives only as an unreachable class." That second answer is the
audit-ready one, and it is *more* damning of the legacy doc than a plain absence would
have been — the endpoint string is right there, and it still is not how the system works.

## Measured costs

| Call | Result | Cost |
|---|---|---|
| `grep "/api/v1/invoices"` | 1 hit (the trap) | ~39 tok |
| `grep "@RequestMapping"` | 2 hits — both class-level | ~59 tok |
| `grep "api/v[0-9]+/invoices"` | 2 hits — reveals the v1→v2 shift | ~69 tok |
| `grep "InvoiceRequestedEvent"` | 16 hits across 4 files | ~613 tok |
| `grep "kafka.send\|KafkaTemplate"` | 7 hits | ~265 tok |
| `read_file PaymentService.java` | whole file | ~646 tok |
| `read_file InvoiceRestClient.java` | whole file | ~323 tok |
| flat recursive inventory of all 25 paths | — | ~438 tok |
| **read every `.java` file** | 22 files | **~5,838 tok** |

Answering both of the ticket's example questions properly — including reachability and
confirming the real Kafka path — lands around **1,500–2,000 tokens**. Roughly a quarter of
just reading everything, and far more defensible, because every conclusion carries a
`file:line` citation instead of a vibe.

## Where the naive approach genuinely falls down

1. **`list_dir` is one level per call.** Enumerating this tree took **41 `list_dir` calls**
   (~761 tok) because Java buries code under `src/main/java/com/meridian/<service>/<layer>/`.
   `MAX_ITERATIONS` is **40**. Walking the directory tree alone exhausts the agent's entire
   iteration budget before it reads a single file. This is a hard blocker, and it is about
   *turns*, not tokens — the same flat inventory costs ~438 tokens in **one** call.

2. **Spring endpoint paths are split across annotations.** `@RequestMapping("/api/v2/invoices")`
   sits on the class; `@GetMapping("/{invoiceId}")` on the method. No single grep yields a
   complete endpoint. Confirming "is there a `POST /api/v2/invoices`?" requires reading the
   controller — cheap (~300–650 tok), but the agent must know to do it rather than trusting a
   grep hit. (In this tree the honest answer is *no POST exists* — invoices are created only
   by the Kafka listener. A grep for `invoices` would never reveal that absence.)

3. **`grep` has no result cap.** It returns every matching line. Sixteen hits here is
   comfortable; a lazy pattern like `Invoice` against a real enterprise tree returns
   thousands. Unbounded output is one careless regex away from a blown context.

4. **`read_file` has no offset/limit.** Fine at 100–200-line classes; the ceiling is a
   3,000-line legacy service class, which is exactly what real migrations contain.

## Recommendation

**No AST parser, no tree-sitter, no symbol index.** At this scale it would be
[speculative machinery](../../../docs/adr/) solving a problem the measurements say does not
exist — and it would make a general-purpose agent Java-specific, which the ticket explicitly
warned against.

Three small changes instead, in priority order:

1. **Recursive listing** (required — the 40-iteration blocker). `list_dir` already has
   `rglob` available in the same module; add a recursive flag or a flat-inventory call so
   the agent orients in one turn. Roughly a one-line change.
2. **A result cap on `grep`** with an explicit `... N more hits, narrow your pattern`
   notice (advisory). Cheap guard, honest failure mode, prevents the one-regex blowout.
   Silent truncation would be worse than none — the agent must know it saw a partial view.
3. **Nothing else.** `read_file` offset/limit only earns its place if ticket 04's tree
   actually contains a monster class; it does not have to.

**The real work is in the prompt, not the tool surface.** Verify must be required to
establish *reachability* before it accepts a documented claim as current: finding the
documented string is not evidence the documented behaviour exists. That is a design
constraint for [Grilling: Verify Operation design](../issues/02-verify-operation-design.md),
and it is the single most important output of this ticket.

## Handoffs

- **To [Grilling: Verify Operation design](../issues/02-verify-operation-design.md)** — the
  mandatory reachability step; the three-way outcome (confirmed / drifted / cannot-tell) now
  has a concrete fourth shape worth naming: *present but unreachable*, which is neither
  "doc is right" nor "doc is wrong".
- **To [Grilling: demo scenario content design](../issues/04-demo-scenario-content-design.md)** —
  the deprecated-but-present legacy class is proven to be the sharpest trap in the scenario.
  Keep it. A naive retriever and a naive grep both fail on it, for the same reason, which is
  the demo's whole thesis in one file.
- **To [Task: build the Verify Operation](../issues/07-build-verify-operation.md)** — recursive
  listing and the grep cap are its work; `MAX_ITERATIONS` needs headroom above 40 for a tree
  this shape.
