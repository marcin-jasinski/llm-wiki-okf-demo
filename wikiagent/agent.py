"""The four Operations (Ingest, Query, Lint, Verify) and their inner tool-calling
loop over the six file primitives (ADR 0002, ADR 0018, README).
"""

import json
import re
import sys
import tempfile
import webbrowser
from datetime import datetime
from pathlib import Path


def parse_loose_json(s: str):
    """Parse JSON that may have extra trailing characters (e.g. from LLM tool calls).

    Some models emit JSON like '{"key": "value"}}}' or '{"key": "value"}extra'.
    This function finds the first valid JSON object and ignores trailing garbage.
    """
    s = s.strip()
    # Quick path: valid JSON
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass

    # Fallback: find the end of the first valid JSON object by bracket counting
    depth = 0
    in_string = False
    escape = False
    for i, ch in enumerate(s):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    # Found the end of the first top-level object
                    return json.loads(s[: i + 1])

    # If we get here, no balanced object was found
    raise json.JSONDecodeError("No valid JSON object found", s, 0)


import markdown

from wikiagent import okf
from wikiagent.primitives import SandboxError

# Full-wiki Lint reads every page before it writes fixes, so it needs more
# headroom than a single Ingest; ceiling stays low enough to stop a runaway loop.
# Verify explores a source tree on top of that (ADR 0018) — it runs one page at
# a time precisely so this budget is per-page and cannot be silently used up
# part-way through a wiki, which would look like "no drift found".
MAX_ITERATIONS = 60

STR = {"type": "string"}


def tool_spec(name, description, params, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": params,
                "required": required,
            },
        },
    }


TOOL_SPECS = {
    "read_file": tool_spec(
        "read_file",
        "Read a file. Paths start with wiki/ (the wiki), sources/ (read-only raw "
        "sources) or code/ (read-only source checkout). Always returns plain text: "
        "binary formats (e.g. .docx) are converted automatically. Never refuse a "
        "file based on its extension — always call this tool first.",
        {"path": STR},
        ["path"],
    ),
    "write_file": tool_spec(
        "write_file",
        "Create or overwrite a wiki page. `path` is a TOOL path and must start with "
        "wiki/ — e.g. wiki/services/payments.md, not services/payments.md. (A path "
        "without it is assumed to mean wiki/, but pass it.) This is a different form "
        "from the bundle-relative `/services/payments.md` used INSIDE page links.",
        {"path": STR, "content": STR},
        ["path", "content"],
    ),
    "list_dir": tool_spec(
        "list_dir",
        "List a directory under wiki/, sources/ or code/. Subdirectories end with '/'. "
        "Pass recursive=true to get the whole subtree in one call — always do that "
        "for code/, whose package directories are deep.",
        {"path": STR, "recursive": {"type": "boolean"}},
        ["path"],
    ),
    "grep": tool_spec(
        "grep",
        "Regex-search file contents. Returns path:line:text hits.",
        {"pattern": STR,
         "root": {"type": "string", "enum": ["wiki", "sources", "code"]}},
        ["pattern"],
    ),
    "fetch_url": tool_spec(
        "fetch_url", "Fetch a URL and return its body as text.", {"url": STR}, ["url"]
    ),
    "append_log": tool_spec(
        "append_log",
        "Append one entry to wiki/log.md. Timestamp and placement are automatic — "
        "pass just the message, e.g. 'Creation: added services/billing.md'.",
        {"message": STR},
        ["message"],
    ),
    "record_supersession": tool_spec(
        "record_supersession",
        "Record that a section of an EXISTING, already-published page is corrected "
        "by the page you are writing from the current source. Never edit the old "
        "page's content yourself for this — this tool does it deterministically: "
        "prefixes the named heading [SUPERSEDED] and links the two pages both ways. "
        "Queued for human confirmation, not applied immediately. old_page/new_page "
        "are bundle-relative paths (e.g. 'services/payments-design.md'); section is "
        "the exact heading text being corrected.",
        {"old_page": STR, "section": STR, "new_page": STR},
        ["old_page", "section", "new_page"],
    ),
}

OKF_CONVENTIONS = """\
You maintain a wiki that is an OKF v0.1 knowledge bundle. Rules for every page you write:
- Every concept page starts with YAML frontmatter delimited by --- lines, containing at \
minimum a non-empty `type:` (e.g. Concept, Person, Playbook, Source Summary, Query Answer), \
plus `title:`, `description:` (one line), optional `tags:` and `timestamp:` (ISO 8601).
- The body is structural markdown (headings, lists, tables). Cite external sources under a \
final `# Citations` heading, numbered.
- Cross-link related concepts with bundle-relative markdown links: [title](/path/page.md). \
Links to not-yet-written pages are allowed.
- `wiki/index.md` is the catalog: sections of `* [Title](path) - one-line description` \
entries. Keep it current on every ingest. It has no frontmatter.
- `wiki/log.md` is the append-only history. Never write it with write_file — call \
`append_log` with a one-line message (e.g. "Update: ..." / "Creation: ..."); it stamps \
the timestamp and appends the entry as a new line at the bottom for you.
- File paths: lowercase, hyphenated, `.md`. Always place concept and source-summary pages \
in a subdirectory named for their kind (e.g. `services/`, `runbooks/`, `incidents/`, \
`sources/`) — never write them at the wiki root. On the xWiki backend each subdirectory \
becomes its own nested space (ADR 0012), so this is what keeps the wiki a browsable \
catalogue there instead of one flat space. `index.md` and `log.md` are reserved names — \
never use them for concepts, and they stay at the wiki root.
- Two path forms, do not mix them: INSIDE a page, links are bundle-relative \
(`[Payments](/services/payments.md)`). In a TOOL argument, the same page is \
`wiki/services/payments.md` — read_file, write_file and list_dir all take the `wiki/` \
prefix. `sources/` means the read-only raw-source tree as a tool path, but a wiki \
subdirectory inside a link, which is why the prefix matters most there.
Explore before writing: read wiki/index.md (and grep) to find existing pages to update and \
link, rather than duplicating them."""

INGEST_PROMPT = """\
Operation: Ingest. Integrate the given source into the wiki:
1. Read the source (read_file for sources/ paths, fetch_url for URLs).
2. Read wiki/index.md and any related existing pages.
3. Write or update concept pages — what is TRUE OF THE SYSTEM, synthesised across every \
source that touches it, cross-linked both ways. A concept page is not a retelling of one \
document. Before writing one, check what it would contain: if it would follow this source's \
own structure section by section, or restate the document end to end, do NOT write it — the \
source summary in step 4 already is that page, and a near-copy under a second title makes \
the wiki look twice its size while doubling what has to be kept true. Prefer updating an \
existing concept page, adding only what this source adds to it.
4. Write a source summary page for the source itself (under `sources/`) — what THIS DOCUMENT \
claims and where it came from, linking to the concept pages its claims landed on. It records \
the document; it is not a second copy of the knowledge.
If the source states its own provenance (a repository path, revision/commit, author, date — \
older documents often carry a revision block), record it on every concept page you write from \
it, as a frontmatter `source_docs:` list of one string per source, e.g. \
`- "svn://host/arch/design.doc@r4821 — J. Kowalski, 2019-03-14"`. It is the audit trail back \
to where a claim came from, so keep it verbatim; a flat list of strings, never nested.
If the source CORRECTS a claim an existing page already makes (a newer document overriding an \
older one), call record_supersession(old_page, section, new_page) — never edit the old page's \
content yourself. old_page/section identify the existing page and its exact heading being \
corrected; new_page is the page you write from this source. This only queues the correction for \
human confirmation; it does not touch either page immediately.
5. Update wiki/index.md and call append_log with a one-line summary.
Finish with a short plain-text report of what you created and updated."""

QUERY_PROMPT = """\
Operation: Query (read-only — you have no write tool). Answer the question from the wiki:
read wiki/index.md, grep for relevant terms, read the relevant pages, then answer.
Your final message is the answer itself, in markdown, citing wiki pages you drew from as \
bundle-relative links. If the wiki cannot answer, say what is missing.
Pages carry a frontmatter `status:` and may have a `# Verification` section. If a page you \
answer from is `drift_detected`, or the claim you are relying on sits under a heading marked \
[DEPRECATED], say so and give the verified position instead — never repeat a superseded \
claim as if it were current. Pass through the `path:line` code citations a Verification \
section gives you; they are the evidence for the answer.
A page may also carry a frontmatter `superseded_by:` (or a heading marked [SUPERSEDED]) — an \
independent, human-authored correction, distinct from Verify's `status`. If a page or section \
you would answer from is superseded, follow the `superseded_by` link, read that page too, and \
answer from it instead — name both the old and the new page. A page carrying `supersedes:` is \
itself the correction; say so and cite the page it corrects."""

LINT_PROMPT = """\
Operation: Lint. Fix STRUCTURAL issues only, and ONLY BY ADDING — never remove or \
reword existing prose (ADR 0007). Allowed fixes:
- concepts mentioned across pages with no cross-reference link: insert the link inline;
- orphan pages (no inbound links): link them from a related page;
- non-conformant pages (missing/empty frontmatter `type`): add the missing field.
Every page is already guaranteed to have an index.md entry — do NOT touch the catalog.
When you edit a page, keep ALL of its existing content verbatim and only insert links or \
frontmatter. A write_file that shrinks a page will be rejected: read the page first and \
preserve every line.
`wiki/AGENTS.md` is the wiki-conventions doc: it is exempt and must never be rewritten.
Do NOT rewrite content, resolve contradictions, or judge staleness — report those instead.
Call append_log with a one-line summary of the fixes. Finish with a plain-text report of \
fixes and of any content-level issues you saw but deliberately left alone."""

VERIFY_PROMPT = """\
Operation: Verify (read-only — you have no write tool). Check what ONE wiki page CLAIMS \
against what the code in code/ actually DOES.

Method:
1. Read the page. List its factual claims about the code — endpoints, message/event names, \
data fields, dependencies, control flow. Ignore prose that makes no checkable claim.
2. Orient in the code with list_dir(recursive=true), then grep for each claim.
3. For EVERY claim, establish REACHABILITY before you believe it. Finding the documented \
string in the code is NOT evidence that the documented behaviour exists: a deprecated or \
dead class still contains the endpoint it used to call. Grep the declaring symbol; if its \
only hits are inside its own declaring file, nothing calls it and it is dead code.
4. Absence must be proved by reading, not by grepping. "There is no POST endpoint" means \
you read the controller and saw only GETs — a grep that returns nothing proves nothing.

Reply with ONE JSON object and no other text:
{"findings": [{"claim": "...", "outcome": "...", "found_at": "...", \
"reachable_from": "...", "code_says": "...", "section": "..."}], "summary": "..."}

- outcome is exactly one of: confirmed | drifted | unreachable | undetermined
  - confirmed   — the doc matches live, reachable code.
  - drifted     — the code contradicts the doc.
  - unreachable — the documented thing exists but nothing calls it.
  - undetermined— you could not establish it either way from the code. SAY THIS rather \
than guessing; a wrong "confirmed" is far worse than an honest "undetermined".
- found_at: `path:line` where the documented thing appears, or "not found in code/".
- reachable_from: `path:line` of a live call site, or an explicit statement that there is \
none and why. This field is mandatory — never leave it empty.
- code_says: for drifted/unreachable, what the code does instead, with `path:line`. If a wiki \
page you have actually seen documents that replacement, link it too as [Title](/path/page.md) \
— never guess a path you have not seen listed or grepped.
- section: the exact heading text on the page this finding concerns, or "" if none.
- summary: one plain sentence for the human.
Cite real paths and real line numbers from your grep hits. Never invent a line number."""

HTML_TEMPLATE = """<!doctype html>
<meta charset="utf-8">
<title>Wiki answer</title>
<style>
body {{ font: 17px/1.6 Georgia, serif; max-width: 46em; margin: 3em auto; padding: 0 1em;
       color: #222; }}
h1, h2, h3 {{ font-family: Helvetica, Arial, sans-serif; }}
code {{ background: #f4f4f4; padding: 1px 4px; border-radius: 3px; }}
pre code {{ display: block; padding: 1em; overflow-x: auto; }}
table {{ border-collapse: collapse; }} td, th {{ border: 1px solid #ccc; padding: 4px 10px; }}
blockquote {{ border-left: 3px solid #ccc; margin-left: 0; padding-left: 1em; color: #555; }}
</style>
{body}
"""


# How many times a turn that produced neither a tool call nor usable text gets
# nudged before the Operation gives up. Without a cap, a model that answers
# nothing burns the full MAX_ITERATIONS in paid API calls to say nothing.
MAX_NUDGES = 3


def is_answer(text: str) -> bool:
    """Whether an Operation's return value is a real result rather than the
    tool loop's own failure sentinel. Callers gate on this before treating the
    string as content: offering to file "stopped: ..." into the wiki, or
    opening it in a browser as an answer, is the same defect as offering to
    file nothing at all."""
    t = (text or "").strip()
    return bool(t) and not t.startswith(("stopped:", "error:"))


def _tool_args(raw: str) -> tuple[dict | None, str | None]:
    """A tool call's arguments as a dict, or (None, message-for-the-model).

    Never raises. Arguments come off the wire from a model, so they are a trust
    boundary, not trusted input: several providers send "" for a zero-argument
    tool (lint_wiki, verify_wiki), and a weak model can send "null" or a bare
    list. Each of those used to escape `parse_loose_json`/`**args` uncaught,
    through the tool loop and out of the REPL — a malformed tool call killed
    the whole session instead of the one call.
    """
    if not (raw or "").strip():
        return {}, None  # zero-argument tool call
    try:
        args = parse_loose_json(raw)
    except (ValueError, TypeError):
        return None, ("error: arguments were not valid JSON — resend this call with a "
                      "single JSON object")
    if not isinstance(args, dict):
        return None, (f"error: arguments must be a JSON object, got "
                      f"{type(args).__name__} — resend this call")
    return args, None


def run_tool_loop(client, model: str, messages: list, tools: list, dispatch,
                  required_tool: str | None = None) -> str:
    """Run one tool-calling exchange to completion (ADR 0002).

    Mutates `messages` in place so callers (the Router REPL) can keep a
    running conversation. `dispatch(name, args) -> str` executes a tool.

    `required_tool`, when set, names a tool the operation cannot be done
    without (e.g. Ingest can never finish without a write_file). Weak models
    sometimes narrate the next step ("I will now ingest it...") instead of
    actually calling the tool, and the API turn ends with no tool_calls —
    which used to read as a completed final answer. If that tool was never
    called, treat the reply as a status update, not a finish, and nudge the
    model to keep going instead of ending the operation early.

    An EMPTY final message is treated the same way, for every Operation and for
    the Router itself. A turn with no tool_calls and no text is not a finished
    answer, but it used to return "" as one — and several providers end a turn
    exactly like that (the text rode in a `reasoning` field the OpenAI-shaped
    response drops, or the model simply stopped). Downstream that produced the
    Query symptom the user reported: the REPL offers to save the answer, and
    there is no answer and no document behind the offer.
    """
    required_tool_called = required_tool is None
    nudges = 0
    stopped = "stopped: iteration limit reached without a final answer"
    for _ in range(MAX_ITERATIONS):
        response = client.chat.completions.create(
            model=model, messages=messages, tools=tools
        )
        if not response.choices or response.choices[0] is None:
            error_msg = (
                f"error: LLM returned empty response (no choices). Response: {response}"
            )
            messages.append({"role": "assistant", "content": error_msg})
            return error_msg
        m = response.choices[0].message
        if not m.tool_calls:
            messages.append({"role": "assistant", "content": m.content})
            if required_tool_called and (m.content or "").strip():
                return m.content
            nudges += 1
            if nudges > MAX_NUDGES:
                stopped = ("stopped: the model produced no answer after "
                           f"{MAX_NUDGES} attempts")
                break
            messages.append({
                "role": "user",
                "content": (
                    f"The task is not done: no {required_tool} call has succeeded "
                    "yet. Call it now instead of describing it — and if an earlier "
                    "call returned an `error:` result, read that error and fix the "
                    "arguments rather than repeating them."
                ) if not required_tool_called else (
                    "Your last message was empty. Reply with the result itself, as "
                    "plain text in this message — not in a tool call, not as "
                    "reasoning."
                ),
            })
            continue
        messages.append(
            {
                "role": "assistant",
                "content": m.content,
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {
                            "name": c.function.name,
                            "arguments": c.function.arguments,
                        },
                    }
                    for c in m.tool_calls
                ],
            }
        )
        for c in m.tool_calls:
            # stderr: stdout belongs to the MCP stdio transport in mcp_server.py
            print(
                f"  [{c.function.name}] {(c.function.arguments or '')[:120]}",
                file=sys.stderr,
            )
            args, arg_error = _tool_args(c.function.arguments)
            if arg_error is not None:
                result = arg_error
            else:
                try:
                    result = dispatch(c.function.name, args)
                except Exception as e:
                    # A failing tool is the model's problem to react to, never
                    # the session's to die of: this is the one place every entry
                    # point's dispatch (Operations' primitives AND the Router's
                    # Operations) funnels through, so one guard here keeps a bad
                    # call from unwinding out of the REPL or the watcher thread.
                    result = f"error: {type(e).__name__}: {e}"
            # Satisfied by a call that SUCCEEDED, not one that was merely made:
            # a model that calls write_file, gets a sandbox error, and closes with
            # a success report is the same phantom-page failure this guard exists
            # to catch — it just arrives via a rejected call instead of no call.
            # `error: ` is _dispatch's uniform prefix for every failed tool.
            if c.function.name == required_tool and not result.startswith("error:"):
                required_tool_called = True
            messages.append({"role": "tool", "tool_call_id": c.id, "content": result})
    # Leave `messages` ending on an assistant turn, not a tool result, so the
    # Router's persistent history stays a valid conversation.
    messages.append({"role": "assistant", "content": stopped})
    return stopped


def _git_dir(code_dir) -> Path | None:
    """The .git directory governing code_dir, or None if it isn't in a repo."""
    if not code_dir:
        return None
    start = Path(code_dir).resolve()
    for d in (start, *start.parents):
        if (d / ".git").is_dir():
            return d / ".git"
    return None


def git_head(code_dir) -> str:
    """The code root's current commit, read straight out of .git (ADR 0018).

    No git binary and no subprocess: ADR 0004 keeps the agent from *mutating*
    git state, and a revision string is a file read. Never an LLM tool — the
    stamp is applied by us, not chosen by the model. Anything unreadable (not a
    repo, a worktree's .git file, a packed ref we can't resolve) is "unknown",
    which is a legitimate stamp: Verify still runs, it just can't say against what.

    Searches upward for .git the way git itself does: CODE_DIR is usually a
    module or service subdirectory, not the repo root, and a subdirectory is at
    its repository's commit.
    """
    git = _git_dir(code_dir)
    if git is None:
        return "unknown"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:10]  # detached HEAD
        ref = head[5:].strip()
        loose = git / ref
        if loose.exists():
            return loose.read_text(encoding="utf-8").strip()[:10]
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(f" {ref}"):
                return line.split()[0][:10]
        return "unknown"
    except OSError:
        return "unknown"


UNCATALOGUED = "## Uncatalogued"


def ensure_index_entries(prims) -> list[str]:
    """Deterministically guarantee every concept page is linked from index.md.

    The LLM is *asked* to keep index.md current on ingest, but that's a judgment
    call it sometimes flubs — it forgets, or overwrites index.md with only its
    own new entry (which the write_file guard then rejects, leaving the page
    unindexed). This is the mechanical backstop: it only ever APPENDS entries for
    pages not already linked, never removes or reorders, so it's safe to run
    after any Operation. Returns the paths it added. Used by Ingest, Lint, and
    the answer-filing step so all three routes leave the catalog complete.
    """
    store = prims.store
    try:
        index = store.read("index.md")
    except (FileNotFoundError, OSError):
        index = ""
    linked = set(okf.LINK_RE.findall(index))
    added, new_lines = [], []
    for rel in okf.concept_pages(store):
        if rel in linked:
            continue
        new_lines.append(okf.index_entry(rel, store.read(rel)))
        added.append(rel)
    if added:
        # ponytail: appends missed entries under one heading of their own rather
        # than slotting each into the LLM's sections. It's a backstop for
        # presence, not curation — Lint/Ingest still organize nicely; this only
        # catches what they dropped. The heading is load-bearing though: a bare
        # append lands under whatever section happens to be last, which put four
        # data-model pages and an API endpoint under "## Sources" and made them
        # read as misfiled rather than as uncatalogued.
        heading = "" if UNCATALOGUED in index else f"\n{UNCATALOGUED}\n"
        prims.write_file("wiki/index.md",
                         index.rstrip("\n") + "\n" + heading + "\n".join(new_lines) + "\n")
        # Derived, not narrated (ticket 14): this write has no model sentence to
        # trust, so it logs its own deterministic summary straight away.
        prims.append_log(f"Index: added missing catalog entries for {', '.join(added)}")
    return added


_INDEX_BULLET_RE = re.compile(r"^\* (?:[^\s\[]+ )?\[")


def refresh_index_badges(prims, rels: list[str]) -> list[str]:
    """Rewrite just the catalog badge on each of `rels`' existing index.md
    line, in place — never its position, title, or description text (ADR 0023
    part B). `ensure_index_entries` only ever appends a page's first entry;
    this is the sibling that keeps an already-catalogued page's badge honest
    after its `status` changes (e.g. a re-verify flips active -> drift_detected).
    Returns the rels whose line was actually found and refreshed.
    """
    store = prims.store
    try:
        index = store.read("index.md")
    except (FileNotFoundError, OSError):
        return []
    lines = index.splitlines()
    targets = set(rels)
    refreshed = []
    for i, line in enumerate(lines):
        if not _INDEX_BULLET_RE.match(line):
            continue
        hit = set(okf.LINK_RE.findall(line)) & targets
        if not hit:
            continue
        rel = next(iter(hit))
        fm, _ = okf.parse_frontmatter(store.read(rel))
        badge = okf.STATUS_BADGE.get(str((fm or {}).get("status") or ""))
        prefix = f"* {badge} [" if badge else "* ["
        lines[i] = _INDEX_BULLET_RE.sub(prefix, line, count=1)
        refreshed.append(rel)
        targets.discard(rel)
    if refreshed:
        prims.write_file("wiki/index.md", "\n".join(lines) + "\n")
    return refreshed


def refresh_stored_links(store) -> list[str]:
    """Re-store every page so its cross-links match what the wiki holds NOW,
    and report the ones pointing nowhere (ADR 0021).

    Link rewriting happens at write time, so a stored link is frozen at the
    moment the page was written, and both directions go wrong on their own:

    - a link to a page written LATER in the same Ingest was a dead target when
      it was stored, and nothing ever revisits it — so the cross-links an Ingest
      is explicitly asked to write "both ways" would stay inert forever;
    - a catalog entry for a page that was never written keeps its promoted live
      URL forever, because the entry only changes when index.md is rewritten.

    One read+write per page after the Operation settles both. The store's read
    reverses its own rewriting, so a page whose links are already correct
    round-trips byte-for-byte and this is a no-op on content.

    Returns the link targets no page in the bundle provides. These are NOT
    removed: OKF §5.3 allows a forward-reference, and a model that narrated a
    page it never wrote leaves one that a human should judge. But an
    unresolvable link is invisible once rendered — it looks like any other link
    until someone clicks it — so the Operation says out loud that it is there.
    """
    known = set(store.walk())
    # AGENTS.md is the read-only conventions doc, and its prose carries example
    # links that are illustrations, not real cross-links.
    pages = [p for p in known if p.endswith(".md") and Path(p).name != "AGENTS.md"]
    dangling: set[str] = set()
    for rel in sorted(pages):
        text = store.read(rel)
        dangling |= {h for h in okf.LINK_RE.findall(text)
                     if "://" not in h and h not in known}
        # ponytail: rewrites every page unconditionally rather than diffing the
        # wire form first — single-digit page counts, and one walk() is ~30% of
        # a write against a real xWiki. Diff before writing if a real bundle
        # makes this slow, or if page-version churn ever matters.
        store.write(rel, text)
    return sorted(dangling)


def _dangling_note(dangling: list[str]) -> str:
    """The operator-facing line for `refresh_stored_links`' report."""
    if not dangling:
        return ""
    return ("\n\n[links] these cross-links point at pages that do not exist — a "
            "reader clicking one gets nothing. Write the page or drop the link: "
            + ", ".join(dangling))


def _rewrite_links(text: str, store, known: set[str], mirror_dir: Path) -> str:
    """Point each cross-link at something the reader can actually follow (ADR
    0015), and never at anything else.

    A page the bundle holds gets exactly one form, decided by the backend: its
    live wiki URL when the store has one (xWiki), otherwise its rendered sibling
    under mirror_dir (local disk). Never a mix of the two.

    A target the bundle does NOT hold is de-linked — the label stays as visible
    text and no <a> is emitted. It used to keep its raw bundle-relative href on
    the theory that this was "inert once rendered", and that is simply not true:
    the answer is opened as a file:// page, so `href="/svc/ghost.md"` resolves
    against the filesystem root and the browser tries to open a .md that is not
    there. That is the same wrong reasoning ADR 0024 already overturned for the
    stored xWiki form — clickable, broken, and indistinguishable from a working
    link until clicked. This surface just never got the fix. The dangling target
    is still reported by name (`_dangling_note`), which is where a human is
    meant to learn about it.
    """
    def repl(m: re.Match) -> str:
        label, rel, frag = m.group(1), m.group(2), m.group(3) or ""
        if "://" in rel:
            return m.group(0)  # an external citation that ends .md, not one of ours
        if rel not in known:
            return label
        url = store.page_url(rel) or (mirror_dir / (rel[:-3] + ".html")).as_uri()
        return f"[{label}]({url}{frag})"
    # normalize_links first: a model citing an existing page with the tool-path
    # prefix (`/wiki/svc/x.md`) would otherwise miss `known` and be de-linked.
    return okf.MD_LINK_RE.sub(repl, okf.normalize_links(text))


def _render_page(md_text: str, store, known: set[str], mirror_dir: Path, out_path: Path) -> None:
    body = markdown.markdown(_rewrite_links(md_text, store, known, mirror_dir),
                             extensions=["tables", "fenced_code"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(HTML_TEMPLATE.format(body=body), encoding="utf-8")


def render_answer_html(answer_md: str, store) -> Path:
    """Render a markdown answer to a styled HTML file, with wiki-page links
    rewritten so they actually work when opened (ADR 0015): the local backend
    renders the whole wiki bundle alongside the answer so multi-hop links stay
    clickable; the xWiki backend rewrites links to the page's live view URL and
    renders nothing locally.
    """
    mirror_dir = Path(tempfile.mkdtemp(prefix="wiki-answer-"))
    known = {p for p in store.walk() if p.endswith(".md")}
    # ponytail: re-renders the whole local bundle on every query (ADR 0015) — O(pages)
    # markdown renders per query. Fine at demo scale; cache by store write-version if a
    # real bundle ever makes this slow.
    for rel in known:
        if store.page_url(rel) is not None:
            continue  # xWiki backend: the page opens live, nothing to render
        _render_page(store.read(rel), store, known, mirror_dir, mirror_dir / (rel[:-3] + ".html"))
    answer_path = mirror_dir / "answer.html"
    _render_page(answer_md, store, known, mirror_dir, answer_path)
    return answer_path


# Outcomes that assert something about the code, and so must carry both
# citations to be believed (ADR 0018: reachability is enforced by the output
# schema, not the prompt). `undetermined` makes no such assertion.
_CITED_OUTCOMES = {"confirmed", "drifted", "unreachable"}


def _enforce_citations(f: dict) -> dict:
    """Downgrade a finding to `undetermined` if it claims an outcome that
    requires citations but is missing found_at or reachable_from. A wrong
    `confirmed` is worse than an honest `undetermined` — the prompt asks the
    model for both fields, but only the schema can make them mandatory."""
    if f.get("outcome") in _CITED_OUTCOMES and not (
        str(f.get("found_at", "")).strip() and str(f.get("reachable_from", "")).strip()
    ):
        return {**f, "outcome": "undetermined"}
    return f


def parse_record(raw: str) -> dict:
    """Parse Verify's JSON reply, tolerating a model that wraps it in prose or
    a ```json fence. Returns {"error": ...} rather than raising: a malformed
    reply is a failed verification, not a crashed REPL."""
    start = raw.find("{")
    if start == -1:
        return {"error": "Verify did not return a JSON record", "raw": raw}
    try:
        record = parse_loose_json(raw[start:])
    except json.JSONDecodeError:
        return {"error": "Verify's JSON record could not be parsed", "raw": raw}
    findings = record.get("findings")
    if not isinstance(findings, list):
        return {"error": "Verify's record has no findings list", "raw": raw}
    record["findings"] = [_enforce_citations(f) for f in findings if isinstance(f, dict)]
    return record


class Operations:
    """The agent's four high-level capabilities, uniform across entry points."""

    def __init__(self, prims, client, model: str):
        self.prims = prims
        self.client = client
        self.model = model
        # Supersession calls Ingest proposes this run, queued for human
        # confirmation, never applied by the model itself (ADR 0022). Reset at
        # the start of every ingest() call — Router merges it into its own
        # pending_supersessions right after, the same handoff Verify's findings
        # already make into pending_records.
        self.pending_supersessions: list[dict] = []

    def _system_prompt(self, operation_prompt: str) -> str:
        parts = [
            OKF_CONVENTIONS,
            f"Today's date is {datetime.now().date().isoformat()}. Use it for frontmatter "
            "`timestamp:` — never invent or reuse a date from an existing page. "
            "wiki/log.md's own timestamps come from append_log automatically.",
        ]
        try:
            conventions = self.prims.read_file("wiki/AGENTS.md")
            parts.append(
                "Additional wiki-specific conventions (AGENTS.md):\n" + conventions
            )
        except (FileNotFoundError, OSError):
            pass
        parts.append(operation_prompt)
        return "\n\n".join(parts)

    def _dispatch(self, name: str, args: dict) -> str:
        # Whitelist, not getattr on a model-supplied string: every Primitives
        # method is reachable by name otherwise, including `reset_writes`, which
        # a hallucinated call would silently clear mid-Operation — the log entry
        # then under-reports what was written.
        if name not in TOOL_SPECS:
            return f"error: unknown tool {name}"
        try:
            fn = getattr(self.prims, name)
            result = fn(**args)
            return json.dumps(result) if isinstance(result, list) else str(result)
        except SandboxError as e:
            return f"error: {e}"
        except Exception as e:
            return f"error: {type(e).__name__}: {e}"

    def _ingest_dispatch(self, name: str, args: dict) -> str:
        """Ingest's write is normal write_file, plus one structured tool that
        is never a Primitives method: record_supersession queues the edit to
        an existing page instead of performing it (ADR 0022) — the model
        decides WHAT is superseded, never how the old page's text changes."""
        if name == "record_supersession":
            self.pending_supersessions.append(dict(args))
            return (f"queued: {args.get('old_page')} section {args.get('section')!r} "
                    f"marked superseded by {args.get('new_page')} — pending human "
                    "confirmation, not yet applied")
        return self._dispatch(name, args)

    def _loop(self, operation_prompt: str, user_msg: str, tool_names: list[str],
              dispatch=None, required_tool: str | None = None) -> str:
        messages = [
            {"role": "system", "content": self._system_prompt(operation_prompt)},
            {"role": "user", "content": user_msg},
        ]
        return run_tool_loop(
            self.client,
            self.model,
            messages,
            [TOOL_SPECS[n] for n in tool_names],
            dispatch or self._dispatch,
            required_tool=required_tool,
        )

    def ingest(self, source: str) -> str:
        """Integrate a sources/ file or a URL into the wiki."""
        # Fresh accumulator for this Operation's own append_log entries (ticket 14):
        # a write left over from an unrelated earlier flow must never get credited
        # to this ingest's "wrote: ..." line.
        self.prims.reset_writes()
        self.pending_supersessions = []
        report = self._loop(
            INGEST_PROMPT,
            f"Ingest this source: {source}",
            ["read_file", "write_file", "list_dir", "grep", "fetch_url", "append_log",
             "record_supersession"],
            dispatch=self._ingest_dispatch,
            required_tool="write_file",
        )
        # Backstop the LLM's index update: guarantee every new page is cataloged
        # even if the ingest forgot to (or its index write was rejected).
        added = ensure_index_entries(self.prims)
        if added:
            report += "\n\n[index] added missing catalog entries: " + ", ".join(added)
        # Pages written mid-run are link targets now; say so if any link isn't.
        return report + _dangling_note(refresh_stored_links(self.prims.store))

    def query(self, question: str, open_browser: bool = True) -> str:
        """Answer a question from the wiki. Read-only (ADR 0006)."""
        # required_tool: an answer that read nothing is not an answer. Weak models
        # end the turn with no tool_calls at all — an empty string, a "the wiki
        # doesn't contain that", or a clarifying question back at the user — and
        # a no-tool-call turn used to read as a finished answer. Observed live on
        # gemini-2.5-flash-lite: two of three questions answered without a single
        # call, against a wiki that held the page. Same guard Ingest uses for
        # write_file; read_file is Query's equivalent floor, since the prompt's
        # first instruction is to read wiki/index.md.
        answer = self._loop(QUERY_PROMPT, question, ["read_file", "list_dir", "grep"],
                            required_tool="read_file")
        # is_answer, not truthiness: a "stopped: ..." sentinel is a non-empty
        # string, and rendering it into an HTML page and popping a browser
        # window says "here is your answer" about a run that produced none.
        if open_browser and is_answer(answer):
            webbrowser.open(render_answer_html(answer, self.prims.store).as_uri())
        return answer

    def verify(self, page: str) -> dict:
        """Check one page's claims against the code root (ADR 0018). Read-only:
        the returned record is applied by a separate deterministic step, never
        by the model. One page per call so the iteration budget is per-page."""
        rel = page.replace("\\", "/").strip("/").removeprefix("wiki/")
        commit = git_head(self.prims.code_dir)
        raw = self._loop(VERIFY_PROMPT, f"Verify this page: wiki/{rel}",
                         ["read_file", "list_dir", "grep"])
        record = parse_record(raw)
        record["page"], record["commit"] = rel, commit
        return record

    def verify_all(self) -> list[dict]:
        """Verify every concept page, one call each — a deterministic loop, not
        one big call, so no page's exploration can eat another's budget."""
        return [self.verify(p) for p in okf.concept_pages(self.prims.store)]

    def _conformance_problems(self) -> list[str]:
        """Mechanical OKF conformance scan over the wiki, backend-agnostic."""
        pages = {
            p: self.prims.store.read(p)
            for p in self.prims.store.walk()
            if p.endswith(".md")
        }
        return okf.check_pages(pages)

    def _lint_dispatch(self, name: str, args: dict) -> str:
        """Lint's write is content-additive only: reject a write_file that shrinks
        an existing page (ADR 0007). Adding a cross-link or a frontmatter field
        only grows a page; a shorter result means Lint dropped real content —
        the 'too radical' failure the user hit. New pages aren't a Lint job, so
        they pass through untouched."""
        if name == "write_file":
            err = self._reject_lint_shrink(args.get("path", ""), args.get("content", ""))
            if err:
                return f"error: {err}"
        return self._dispatch(name, args)

    def _reject_lint_shrink(self, path: str, content: str) -> str:
        rel = path.replace("\\", "/").strip("/").removeprefix("wiki/")
        try:
            old = self.prims.store.read(rel)
        except (FileNotFoundError, OSError, ValueError):
            # Best-effort "is there an old version to preserve?" — never a path
            # check. An illegal path (traversal -> ValueError from the store)
            # must fall through to write_file, whose sandbox reports it to the
            # model as an `error:` result; raising here killed the Operation.
            return ""  # new page or unreadable — nothing to preserve
        # ponytail: 0.9 tolerates whitespace/reflow noise while still catching a
        # real deletion; tighten to 1.0 if reflow proves not to happen in practice.
        if len(content.strip()) < len(old.strip()) * 0.9:
            return (f"lint may not remove content from wiki/{rel}: the new version is "
                    "shorter than the current one. Lint only ADDS cross-links and "
                    "frontmatter — read the page and preserve all existing content.")
        return ""

    def lint(self) -> str:
        """Self-heal structural issues (ADR 0007)."""
        self.prims.reset_writes()  # ticket 14: this Operation's own write accumulator
        added = ensure_index_entries(self.prims)  # deterministic: everything indexed
        user_msg = "Lint the wiki now."
        if added:
            user_msg += (
                "\n\n(index.md already backfilled with catalog entries for: "
                + ", ".join(added) + " — leave the catalog to that; focus on cross-links.)"
            )
        problems = self._conformance_problems()
        if problems:
            user_msg += (
                "\n\nA mechanical conformance scan already found these "
                "non-conformant pages — fix each one:\n" + "\n".join(problems)
            )
        report = self._loop(
            LINT_PROMPT, user_msg,
            ["read_file", "write_file", "list_dir", "grep", "append_log"],
            dispatch=self._lint_dispatch,
        )
        # Lint's whole job is adding cross-links, so re-point them all.
        return report + _dangling_note(refresh_stored_links(self.prims.store))
