# llm-wiki-okf-demo

AI agent that maintains an OKF-conformant wiki using the LLM Wiki pattern.
This repo is the agent only — the wiki it works on (sources + pages) lives in a separate git repo or directory you point it at.

Runs against OpenRouter or a local LM Studio model, interchangeably, via a single OpenAI-compatible client. The wiki's storage is likewise pluggable — local disk or a self-hosted xWiki — behind an unchanged tool surface (see [Storage backends](#storage-backends)).

## The idea in one paragraph

Every page the agent writes is a valid OKF concept document (frontmatter + `type`, `index.md`/`log.md`, cross-links) — so this demo isn't "LLM Wiki" and "OKF" as two separate things, it's OKF as the wire format for an LLM-Wiki-maintained knowledge base.

## Four Operations

The agent has exactly four high-level capabilities, uniformly available from every interface:

- **Ingest** — read a local file or fetch a URL, integrate it into the wiki (new/updated concept pages, updated `index.md`, appended `log.md` entry).
- **Query** — answer a question by reading the wiki, render the answer as a styled HTML page opened in your browser. Read-only — never writes anything on its own.
- **Lint** — self-heal structural issues: orphan pages, missing cross-references, concepts mentioned but not yet documented. Writes fixes directly, but only structural ones — no content judgment calls (contradictions, staleness) are auto-resolved. See [`docs/adr/0007`](docs/adr/0007-structural-only-lint.md).
- **Verify** — check what a page *claims* against what the Evidence Tree in `EVIDENCE_DIR` actually says, one page per call. Read-only: it returns findings (`confirmed` / `drifted` / `unreachable` / `undetermined`), each carrying the line it was found at *and* the line proving it still in force — because finding a documented endpoint in a dead class, or a clause in a repealed statute, is not evidence the thing still applies. Writing findings onto pages is a separate, deterministic, `y/n`-gated step. Ingest can also *request* a check on a page it has just written (`AUTO_VERIFY`, on by default) — the requested pages are verified after the ingest finishes and their findings join the same apply queue, still gated, still nothing written until a human presses `y`. See [`docs/adr/0018`](docs/adr/0018-verify-operation.md), [`docs/adr/0019`](docs/adr/0019-okf-drift-schema.md), [`docs/adr/0026`](docs/adr/0026-evidence-tree.md) and [`docs/adr/0027`](docs/adr/0027-ingest-requested-verification.md).

Each Operation runs its own inner tool-calling loop over six sandboxed file primitives (`read_file`, `write_file`, `list_dir`, `grep`, `fetch_url`, `append_log`). `write_file` is only ever allowed inside `WIKI_DIR` — the Raw Sources Directory and the Evidence Tree (`evidence/`) are read-only to the agent, enforcing the "raw sources are immutable" rule from the LLM Wiki spec at the tool level, not just by convention. `log.md` is append-only and can only be touched via `append_log`, which stamps the timestamp and appends the entry as a new line at the bottom deterministically — not left to the model to format.

## How you run it

One entry point:

```
uv run main.py
```

This starts:
- a **background watcher**, polling `RAW_SOURCES_DIR` — drop a new source file in and it gets ingested automatically;
- a **foreground REPL** — talk to it in plain language ("how do I do X?", "ingest sources/notes.md", "lint the wiki") and the agent (the *Router*) figures out which Operation to call. See [`docs/adr/0008`](docs/adr/0008-single-process-router.md). After every Query answer it asks `y/n` to file the answer into the wiki verbatim (deterministic, human-gated — [`docs/adr/0006`](docs/adr/0006-human-gated-ingest.md), [`docs/adr/0014`](docs/adr/0014-automatic-answer-filing.md)).

For external MCP hosts (Claude Desktop, Claude Code, etc.) the same four operations are also available as an MCP server, run separately:

```
uv run mcp_server.py
```

## Configuration

Copy `.env.example` to `.env`:

```
WIKI_DIR=/path/to/wiki-repo/wiki
RAW_SOURCES_DIR=/path/to/wiki-repo/raw

LLM_BACKEND=openrouter          # or: lmstudio
OPENROUTER_API_KEY=sk-...
MODEL_NAME=...                  # model used on the openrouter backend
LMSTUDIO_BASE_URL=http://localhost:1234/v1
LMSTUDIO_MODEL=...              # model used on the lmstudio backend

WIKI_BACKEND=local              # or: xwiki (see Storage backends)
```

`WIKI_DIR` and `RAW_SOURCES_DIR` are configured separately, and **must not overlap** — they typically live side by side inside one git repo you've cloned locally (e.g. `repo/wiki` and `repo/raw`), but nothing requires that. On the local backend this repo never runs `git` on your behalf — after Ingest or Lint writes files, you review `git diff` and commit by hand. See [`docs/adr/0004`](docs/adr/0004-git-stays-manual.md).

## Storage backends

The wiki lives behind a pluggable Wiki Store, selected by `WIKI_BACKEND` and fixed for the process (ADR [`0011`](docs/adr/0011-pluggable-wiki-store.md)). The LLM never sees which is active — the same five file primitives work on both:

- **`local`** — the OKF bundle is plain files under `WIKI_DIR`.
- **`xwiki`** — the bundle lives in a self-hosted xWiki space. The agent auto-spawns a thin xWiki MCP server (over stdio, wrapping xWiki's REST API) and stores each page as verbatim `markdown/1.2`, so exporting the space reproduces a conformant OKF bundle byte-for-byte (ADR [`0012`](docs/adr/0012-okf-on-xwiki-mapping.md)). Extra config:

  ```
  WIKI_BACKEND=xwiki
  XWIKI_BASE_URL=http://localhost:8080
  XWIKI_USER=superadmin
  XWIKI_PASSWORD=...
  XWIKI_SPACE=WikiDemo          # the write sandbox — writes never escape it
  ```

  Stand up a local demo xWiki with `docker/docker-compose.yml` + `docker/setup_xwiki.py`. There's no `git diff` gate on xWiki: writes are gated by ingest approval (ADR [`0006`](docs/adr/0006-human-gated-ingest.md)) and audited/rolled back via xWiki's native page history (ADR [`0013`](docs/adr/0013-remote-review-gate.md)).

If `WIKI_DIR` has an `AGENTS.md` at its root, the agent reads it and folds it into its system prompt as domain-specific guidance on top of the baked-in OKF conventions. The demo ships one at `demo/wiki/AGENTS.md` — the page-kind taxonomy (directory ↔ `type:`, titles, slugs) that OKF deliberately leaves to the producer. It is human-owned and tracked in git, so the reset scripts treat it as baseline rather than generated content: `reset_sources.py` keeps it when clearing `demo/wiki/`, and `reset_xwiki.py` re-uploads it to the space after the wipe (a space is not the repo, so it has to be pushed back). Either reset leaves it installed, so the manual flow picks it up without `setup_legacy_demo.py`.

## Pointing it at another domain

Every system prompt the agent sends is a Markdown file under [`wikiagent/prompts/`](wikiagent/prompts/) — `conventions.md` (the OKF preamble), one per Operation (`ingest.md`, `query.md`, `lint.md`, `verify.md`), `router.md`, and `evidence.md`, a one-line description of what the third tree holds. A **Domain Pack** is a directory that overrides any of them by filename:

```
DOMAIN_DIR=domains/policy
```

Overrides are per file and optional — a pack that only needs Verify to know what "in force" means for a statute is one `verify.md`, and everything else falls back to the built-in. Files are read per Operation, so editing one takes effect on the next turn without restarting the REPL. A file the pack names wrong falls back rather than raising, so a typo costs that prompt and not the session. See [`docs/adr/0025`](docs/adr/0025-domain-pack.md).

[`domains/policy/`](domains/policy/) is a worked second domain: a company staff handbook, where the Evidence Tree holds the signed policy documents and the wiki holds the derived "how we actually work here" pages. Its `README.md` gives the four-line `.env` that swaps to it, and the corpus lives in [`demo/policy/`](demo/policy/).

Two things deliberately stay put. Tool descriptions and the tool loop's nudge text are **not** overridable: every one of them encodes a guard against an observed model failure, and a pack author retuning them would silently drop protections they have no way to know about. And `AGENTS.md` stays in the wiki, not the pack — page kinds and title rules belong to whoever owns the wiki, the *method* belongs to whoever runs the agent.

Sources can be markdown, plain text, or **`.docx`** — a Word file is converted to markdown (headings, lists, tables, bold) on read, so the agent ingests real legacy design documents rather than markdown stand-ins. See [`docs/adr/0020`](docs/adr/0020-docx-sources.md).

## Try it

[`docs/demo.md`](docs/demo.md) is a scripted walkthrough — ingest → query → lint over a fictional SaaS company's docs (`demo/sources.baseline/`), first on the local backend, then the same beats on xWiki with a one-line `.env` change.

A second scenario's corpus is in the repo but its walkthrough is not written yet: `demo/sources.legacy/` holds two 2019 `.docx` design documents carrying SVN provenance, and `demo/code/` a buildable Spring/Maven tree they have drifted from — the inputs Verify is meant to catch that drift with. Point `EVIDENCE_DIR` at `demo/code` to try it. Building the tree needs a JDK and Maven; the agent itself only reads it.

## Design docs

- [`docs/demo.md`](docs/demo.md) — the end-to-end demo walkthrough
- [`CONTEXT.md`](CONTEXT.md) — glossary of this project's own vocabulary
- [`docs/adr/`](docs/adr/) — architectural decisions and why
