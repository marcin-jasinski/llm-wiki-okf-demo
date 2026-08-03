# Task: prompts become Markdown files, with a Domain Pack override

Labels: wayfinder:task, ready-for-agent
Status: closed
Blocked-by: — (frontier)
Map: ../MAP.md

## Goal

Move every system prompt out of Python and into `wikiagent/prompts/*.md`, resolved through a
loader that prefers `$DOMAIN_DIR/<name>.md` when it exists. Behaviour must be identical
afterwards: same prompt text reaching the model, same tests passing.

Design is settled in **[ADR 0025](../../../docs/adr/0025-domain-pack.md)** — build it, do not
re-decide it.

## Scope

**Moves to `wikiagent/prompts/`:**

| file | from |
|---|---|
| `conventions.md` | `agent.OKF_CONVENTIONS` |
| `ingest.md` | `agent.INGEST_PROMPT` |
| `query.md` | `agent.QUERY_PROMPT` |
| `lint.md` | `agent.LINT_PROMPT` |
| `verify.md` | `agent.VERIFY_PROMPT` |
| `router.md` | `router.ROUTER_PROMPT` |
| `evidence.md` | *new* — one line describing what the third tree holds |

**Stays in code:** all seven `TOOL_SPECS` descriptions, the `run_tool_loop` nudge strings, and
every `error:` message. ADR 0025 gives the reasoning; the short version is that their text is
load-bearing for guards a pack author cannot know about.

**The one interpolation:** `read_file`, `list_dir` and `grep` each describe the third tree in
prose. That sentence becomes a `.format()` slot filled from `evidence.md`. Note this makes
`TOOL_SPECS` depend on the loader — decide whether it becomes a function or stays a constant
built once at import. Prefer whichever keeps `_dispatch`'s `if name not in TOOL_SPECS`
whitelist working unchanged, because that check is a security boundary.

**Strip from `conventions.md`:** the four hardcoded example directories (`services/`,
`runbooks/`, `incidents/`, `sources/`). `AGENTS.md` carries the real taxonomy and the two
currently disagree.

## Constraints

- **Read at call time, not at import.** A file read per Operation is nothing next to an LLM
  round trip, and hot-editing a prompt is most of what pack authoring is.
- **`DOMAIN_DIR` is optional.** Unset means built-ins only. An unreadable or missing override
  file falls back rather than raising — a pack with a typo in a filename should degrade to
  the default, not kill the REPL.
- **`_system_prompt`'s assembly order is unchanged:** conventions, then the date line, then
  `wiki/AGENTS.md` if present, then the Operation prompt. `AGENTS.md` is still read through
  the store, not the filesystem — it lives in the wiki (ADR 0025) and on xWiki it is a page.
- The date line in `_system_prompt` is generated, not prose. It stays in Python.

## Deliverable

- `wikiagent/prompts/` with seven files, byte-equivalent prose to today's constants except
  for the directory-name strip.
- A loader (a function, not a class — there is one lookup rule).
- `DOMAIN_DIR` in `Settings`, `load_settings`, and `.env.example` with a comment.
- Tests: fallback when `DOMAIN_DIR` is unset; override wins when a file is present; missing
  override file falls back; the `evidence.md` slot reaches all three tool descriptions.
- A note in `README.md` on writing a pack.
