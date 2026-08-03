# llm-wiki-okf-demo

A demo agent implementing the LLM Wiki pattern over an OKF-conformant wiki, using a tool-calling loop against OpenRouter or local LM Studio. This glossary only defines terms specific to this project's own design — it assumes familiarity with the LLM Wiki and OKF source specs for their own vocabulary (Concept, Frontmatter, Bundle, etc.).

## Language

**Wiki Directory** (`WIKI_DIR`):
The OKF-conformant bundle — concept pages, `index.md`, `log.md` — that the agent reads and writes. Configured independently of the Raw Sources Directory; they typically live side by side in one git repo the user manages, but nothing requires that. The agent itself never runs git.
_Avoid_: database, knowledge base, vault, wiki repo

**Raw Sources Directory** (`RAW_SOURCES_DIR`):
Where immutable input documents live — dropped in locally or fetched via URL. Read-only to the agent (enforced by the file-primitive sandbox, not just convention); the background watcher polls it for new files to Ingest.
_Avoid_: uploads, inbox, raw/ (no longer a fixed subfolder name — it's its own configured path)

**Operation**:
One of the agent's four high-level capabilities — Ingest, Query, Lint, Verify. Exposed uniformly as callable tools to both the Router and the MCP server, so every entry point shares identical behavior.
_Avoid_: command, mode

**Evidence Tree** (`EVIDENCE_DIR`):
The third virtual tree, `evidence/` — the authoritative corpus the Verify Operation reads to check what the wiki claims against what is actually the case. A source checkout in this repo's own demo; a set of published policy documents, statutes or standards in another domain. What it holds is the Domain Pack's to say (ADR 0026); that it is read-only is not — enforced in the primitive layer like the Raw Sources Directory. Never pluggable: always local disk, even when the wiki lives on xWiki (ADR 0018).
_Avoid_: code root / `code/` (the pre-ADR-0026 name — it asserted the domain is software), repo, src, corpus

**Finding**:
One verified claim produced by Verify, carrying its outcome — `confirmed`, `drifted`, `unreachable`, or `undetermined` — plus two mandatory citations: where the documented thing was found in the Evidence Tree (`found_at`), and what proves it in force (`reachable_from`). A `drifted` or `unreachable` finding also carries `code_says` — what the evidence says instead. That third key kept its software-flavoured name for the same migration reason `reachable_from` did (ADR 0026); it renders as "what the evidence says instead" and means exactly that in every domain. `confirmed` means the doc matches evidence that is present and in force; `undetermined` means Verify could not establish either way and refuses to guess. Collapsing those two is the failure mode the schema exists to prevent (ADR 0018).
_Avoid_: issue, violation, drift (alone — drift is one of four outcomes, not the category)

**Verification Section**:
The `# Verification` block appended to a concept page, holding one bullet per Finding plus the run's date, commit stamp and rolled-up page status. Replaced wholesale on every re-verify — never appended to — so a page carries its current trust state rather than a sediment of old reports (ADR 0019). Distinct from `log.md`, which keeps the run-by-run history.
_Avoid_: drift report, audit block

**Reachability**:
Whether a documented thing is actually in force, as opposed to merely present in the Evidence Tree. Established by finding what puts it in force, never by finding the documented string — a `@Deprecated` class nothing constructs will match a grep for the endpoint it names while describing behavior the system no longer has, and a repealed clause is still printed in the statute book. Verify's `unreachable` outcome is exactly this case. The name is software-flavored and the concept is not; it was kept over `not in force` because renaming it would migrate every applied Verification section (ADR 0026).
_Avoid_: liveness, usage, presence (that's the thing reachability is defined against)

**Router**:
The top-level tool-calling loop behind the interactive REPL. Its LLM-facing tools are the four Operations; it interprets the user's natural language and decides which to invoke. Distinct from the inner tool loop each Operation runs over the file primitives (read_file/write_file/list_dir/grep/fetch_url). Filing the last Query answer into the wiki verbatim is a separate, deterministic (non-LLM) REPL step — a y/n prompt shown after every Query answer, not a Router tool (ADR 0006, amended by ADR 0014).
_Avoid_: dispatcher, orchestrator

**Wiki Store**:
The pluggable storage interface behind the six file primitives — the one seam where local disk (`WIKI_DIR`) and remote xWiki implementations diverge. The LLM never sees which store is active; Operations and prompts are store-agnostic. Selected per process via `WIKI_BACKEND`.
_Avoid_: backend (alone — ambiguous with the LLM backend), driver, adapter

**Stored Link Form**:
What a cross-link actually looks like in storage, as opposed to the one bundle-relative form (`[title](/path/page.md)`) every layer above the Wiki Store sees. Each store rewrites on write and reverses on read: xWiki stores the target's live view URL, local disk stores a path relative to the page holding the link. Neither is directly clickable in the other's world, which is why the conversion is the store's job and not the model's (ADR 0021).
_Avoid_: canonical link (ambiguous — the bundle-relative form is the canonical one), link format

**Dangling Link**:
A cross-link whose target page exists nowhere in the bundle. Legal under OKF §5.3 as a forward-reference to a not-yet-written concept, and indistinguishable from a model's phantom page — one it narrated writing and never wrote. Never promoted to a live URL and never auto-removed; reported by name after every write Operation so a human decides which it is (ADR 0021).
_Avoid_: broken link (says it's a defect, which begs the question), orphan (already means a page with no *inbound* links)

**xWiki MCP Server**:
Our thin, agent-agnostic MCP server exposing generic xWiki page tools (`get_page`, `put_page`, `list_pages`, `delete_page`) over stdio, wrapping xWiki's REST API. Auto-spawned by the agent when the xWiki Wiki Store is active. Distinct from `mcp_server.py`, which exposes the three Operations to external MCP hosts.
_Avoid_: conflating it with the Operations MCP server

**Wiki Conventions doc** (`AGENTS.md`):
An optional file at the Wiki Repo root, supplied by whoever owns that repo, appended to the system prompt to add wiki-specific guidance (page kinds, directory/type table, title and slug rules). Realizes the LLM Wiki spec's "schema" layer. Distinct from the Domain Pack and deliberately not absorbed into it: this belongs to the wiki and travels with it — on the xWiki backend it is a live page an editor can read — while the pack belongs to whoever runs the agent (ADR 0025).
_Avoid_: schema — OKF already reserves "Schema" for the `# Schema` body heading (an asset's columns/fields); reusing it for this file would collide with that meaning.

**Domain Pack** (`DOMAIN_DIR`):
A directory of Markdown files overriding the agent's prompts — one per Operation, plus the shared conventions preamble and the one-line description of what the Evidence Tree holds. Any file it omits falls back to the built-in shipped in `wikiagent/prompts/`, so a pack may be a single file. It carries the *method* a domain needs (how Ingest decides a source deserves its own page, what Verify treats as proof); the Wiki Conventions doc carries the *taxonomy*. Read at call time, so an edit takes effect on the next turn (ADR 0025).
_Avoid_: plugin, profile, theme, config (it is prose, not settings)

**Supersession**:
The explicit, wiki-stated fact that a newer document corrects a specific claim on an older
page — distinct from `status`, which is Verify's code-vs-doc drift signal and never
supersession's. Marked at claim granularity: the superseded heading gets a `[SUPERSEDED] `
prefix (original prose untouched, same mechanism as `[DEPRECATED]` but a distinct tag, since
the two facts are independent and can both apply to one heading), and both pages carry a flat
frontmatter pointer to the other (`superseded_by` / `supersedes`). Detected by Ingest as a
model judgment, but written through a structured tool and deterministic apply, gated by a
human y/n — the one Ingest write that isn't unguarded (ADR 0022).
_Avoid_: deprecated (that tag means Verify found code drift, not doc lineage), status (orthogonal, not a value of it)

**Self-Healing Lint**:
The Lint Operation's behavior of directly writing fixes for structural issues (orphan pages, missing cross-references, unlinked mentioned concepts) instead of only reporting them. Deliberately excludes content-judgment fixes (contradictions, staleness) — those stay undetected/unfixed by this Operation.
_Avoid_: auto-fix, health-check
