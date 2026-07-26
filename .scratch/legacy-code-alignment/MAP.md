# Map: Legacy Architecture Onboarding & Code Alignment — the drift demo

Labels: wayfinder:map
Status: open (charted 2026-07-26)
Children: issues/01 … issues/08

## Destination

A **second flagship demo**, shipped and live-verified, showing LLM Wiki + OKF doing
what naive chunk retrieval cannot: legacy 2019 `.docx` design docs for **Payments &
Invoicing** (carrying SVN-style provenance) are ingested; a new fourth Operation,
**Verify**, checks them against a real buildable Spring/Maven tree in-repo; the drift
is caught (legacy doc says synchronous `REST /api/v1/invoices`, the code emits
`InvoiceRequestedEvent` over Kafka); the drift is written into the wiki as OKF
metadata + `[DEPRECATED]` markers + callouts; pages are published to xWiki; Q&A returns
audit-ready answers pointing at both the superseded source doc and the code that
supersedes it. Plus one **re-verify beat**: edit the Java code, re-run Verify, watch a
page flip back to `drift_detected` against a new commit.

Done = `docs/demo-legacy.md`, a scripted walkthrough with **real captured output from an
end-to-end run against the running xWiki**, plus tests covering the new Verify path and
`.docx` ingest.

## Notes

- **Execution is in scope for this map.** Task tickets build; they do not merely decide.
- Follow-up effort after the `okf-demo` map (closed 2026-07-11) and `repl-ux-fixes`
  (closed 2026-07-13). The agent, both storage backends, and ADRs 0001–0017 already exist
  and work — this map extends them, it does not rebuild them.
- Specs in-repo: `docs/concepts/okf_spec.md` (OKF v0.1), `docs/concepts/llm-wiki.md`.
  Vocabulary: `CONTEXT.md`. Decisions: `docs/adr/0001–0017`.
- New architecture-shaping decisions become ADRs (next free number: 0018). Use
  /domain-modeling; add new vocabulary to `CONTEXT.md`.
- Skills per ticket type: /research, /grilling, /domain-modeling, /prototype, /tdd on build tickets.
- **Charting decisions (pre-ticket, from the grilling session):**
  - *No vector-RAG baseline arm is built.* The contrast is made in prose in the
    walkthrough; the proof burden sits entirely on the OKF arm being visibly audit-ready.
  - Meridian (`demo/sources.baseline/`, `docs/demo.md`) **stays** — this is a second
    scenario, not a replacement.
  - Codebase is **synthetic, in-repo, and buildable** (Maven + pom.xml, compiles). The
    agent still only reads source; the build exists for credibility. Adds a JDK/Maven
    prerequisite to the demo.
  - Legacy docs are **real `.docx`**, parsed with `python-docx` (pure Python, no system
    deps). Not `.doc` binary, not markdown stand-ins.
  - Code-vs-doc verification is a **fourth Operation, Verify** — not folded into Ingest,
    and not an extension of Lint (ADR 0007's structural-only rule stands).
  - **No SVN server.** Provenance is metadata only: repo path, r-number, author, 2019 date,
    carried in the legacy docs and recorded in OKF frontmatter.
  - Headline path is a **frontier model via OpenRouter**; local LM Studio stays supported
    but is documented as best-effort for Verify (see the Lint caveat in `docs/demo.md`).
  - Demo arc is **one-shot migration + one re-verify beat**, not a multi-commit lifecycle.
- OKF §"not an error" already permits unknown additional frontmatter keys, so drift
  metadata is legal in the spec — ticket 03 is a design question, not a spec fight.
- Do not assume unstated requirements — HITL tickets are genuinely HITL.

## Decisions so far

<!-- one line per closed ticket -->

_None yet — map just charted._

## Not yet specified

- Whether Query needs changes to surface **code line-number citations** end to end
  (answer → wiki page → `PaymentService.java:47`). Sharpens once 02 and 03 settle what
  evidence a drift record carries and how it is written on the page.
- Whether the background watcher should auto-run Verify after ingesting a source, or
  whether Verify stays explicitly invoked. Depends on 02's cost/latency shape.
- How the JDK/Maven prerequisite is handled in the walkthrough and in CI/tests — whether
  anything ever actually compiles the demo tree, or the `pom.xml` is credibility-only.
- Whether `demo-legacy.md` also runs on the local backend, or xWiki only.

## Out of scope

- **A real vector RAG baseline arm** (Qdrant/Milvus/embeddings + eval harness) — ruled out
  during charting; the contrast is made in prose.
- **A real SVN server** (svnserve/`file://` repo with genuine history) — provenance is
  metadata only.
- **Retiring the Meridian demo** — it stays as the happy-path walkthrough.
- **Multi-commit drift lifecycle** — one re-verify beat only.
- **A stakeholder-facing deck / non-technical narrative artifact** — the walkthrough is the
  deliverable.
