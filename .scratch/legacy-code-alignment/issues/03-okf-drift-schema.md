# Grilling: OKF drift & provenance schema

Labels: wayfinder:grilling
Status: ready-for-human
Blocked-by: —
Map: ../MAP.md

## Question

How is drift represented on the page, in OKF, such that a reader (human or LLM) cannot
mistake a superseded claim for a live one? Record as an ADR (next free: 0018/0019).

- **Frontmatter.** Which keys: page `status` (`active` / `deprecated` / `drift_detected`),
  the commit last verified against, the originating source doc(s) with SVN provenance
  (`svn://…/design.doc r4821`, author, 2019 date), a verified-at timestamp. Exact key names
  and value shapes. OKF permits unknown additional keys, so this is a design choice — but it
  should read as if it could become a spec extension, not as ad-hoc junk.
- **Body conventions.** How a superseded section is marked (`[DEPRECATED]` heading prefix?
  a callout block? both), what the drift callout says, and crucially **what evidence it
  carries**: the code path and line range that contradicts the doc, and the claim it
  contradicts. This is the audit-ready payload the whole demo rests on.
- **Old vs new.** Does the superseded claim stay on the page (struck through, marked) or move
  to a history section? Keeping it is what makes the demo's point — a chunk retriever would
  surface it undecorated — but it must be unmistakably dead.
- **Graph.** Which cross-links a drift record emits (`[[…]]` to the ADR, to the successor
  concept page, to the source doc page), and whether a deprecated concept stays in `index.md`.
- **`log.md`.** What Verify appends, and in what form.

Check it round-trips: the resulting pages must still pass the existing Lint conformance scan
and render correctly on xWiki (ADRs 0012, 0016, 0017). Use /grilling and /domain-modeling.
