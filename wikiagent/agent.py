"""The four Operations (Ingest, Query, Lint, Verify) and their inner tool-calling
loop over the six file primitives (ADR 0002, ADR 0018, README).
"""

import json
import os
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

PROMPT_DIR = Path(__file__).parent / "prompts"


def temperature() -> float:
    """Sampling temperature for every LLM call — 0 unless LLM_TEMPERATURE says
    otherwise.

    Every call this agent makes is a tool call or a structured record; there is
    no turn where invention is the point, and the 0.7-0.8 that local presets
    ship with is what turns a small model's tool arguments into near-misses
    (a path that almost exists, a heading that is almost the page's).

    A knob rather than a constant because it is a calibration knob: a model that
    locks onto the same failing call sometimes needs a nudge off zero to break
    out. Read per call, not at import — `load_dotenv()` runs in load_settings,
    which happens after this module is imported.
    """
    try:
        return float(os.getenv("LLM_TEMPERATURE") or 0)
    except ValueError:
        return 0.0


_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def strip_reasoning(text: str | None) -> str | None:
    """An assistant message's actual content, with any inline reasoning block
    removed.

    Reasoning models (Qwen 3.x and friends, served locally) put their thinking
    in `<think>...</think>` and it lands in `content` verbatim whenever the
    server's chat template doesn't split it into `reasoning_content`. Two things
    downstream take `content` at face value and hand it to a human: the Query
    answer that gets rendered to HTML, and the Router's relay of it.

    An UNTERMINATED block (the model hit its token ceiling mid-thought) leaves
    nothing but reasoning, so everything from the opener on goes too. That
    yields "", which the tool loop already treats as an unfinished turn and
    nudges — the right outcome, and better than answering with a half-thought.
    """
    if not text:
        return text
    text = _THINK_RE.sub("", text)
    return text.split("<think>")[0].strip()


def load_prompt(name: str) -> str:
    """The text of one system prompt, from the Domain Pack if it supplies it
    (ADR 0025).

    `$DOMAIN_DIR/<name>.md` wins over the built-in `wikiagent/prompts/<name>.md`;
    anything the pack omits — or names wrong, or leaves unreadable — falls back,
    because a typo in a pack filename should cost that one prompt, not the REPL.

    Read at call time, not at import: a file read per Operation is nothing next
    to an LLM round trip, and it means editing a prompt takes effect on the next
    turn instead of on the next restart, which is most of what pack authoring is.
    DOMAIN_DIR is read from the environment here rather than threaded down from
    Settings for the same reason — the lookup has to happen per call, and
    `load_dotenv()` has already populated the environment by then.
    """
    domain_dir = os.getenv("DOMAIN_DIR")
    if domain_dir:
        try:
            return (Path(domain_dir) / f"{name}.md").read_text(encoding="utf-8").strip()
        except OSError:
            pass
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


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
        "sources) or evidence/ ({evidence}). Always returns plain text: "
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
        "List a directory under wiki/, sources/ or evidence/ ({evidence}). "
        "Subdirectories end with '/'. "
        "Pass recursive=true to get the whole subtree in one call — always do that "
        "for evidence/, whose directories are often deep.",
        {"path": STR, "recursive": {"type": "boolean"}},
        ["path"],
    ),
    "grep": tool_spec(
        "grep",
        "Regex-search file contents. Returns path:line:text hits. The evidence/ root "
        "holds {evidence}.",
        {"pattern": STR,
         "root": {"type": "string", "enum": ["wiki", "sources", "evidence"]}},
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
    "request_verification": tool_spec(
        "request_verification",
        "Ask for a page you have just written to be checked against evidence/ "
        "once this ingest finishes. Queued, not run now, and never run by you. "
        "Each request costs a full separate verification run, so ask only for a "
        "page whose claims the evidence can actually settle — a page of figures, "
        "rules or interfaces taken from a secondary account. `page` is a "
        "bundle-relative path (e.g. 'policies/leave.md'); `reason` is one line "
        "on why this page is worth checking.",
        {"page": STR, "reason": STR},
        ["page", "reason"],
    ),
    "record_findings": tool_spec(
        "record_findings",
        "Report the result of verifying one page. Call this exactly ONCE, as the "
        "last thing you do — it ends the verification. One entry per checkable "
        "claim the page makes.",
        {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "claim": STR,
                        "outcome": {"type": "string", "enum": list(okf.OUTCOMES)},
                        "found_at": STR,
                        "reachable_from": STR,
                        "code_says": STR,
                        "section": STR,
                    },
                    "required": ["claim", "outcome", "found_at", "reachable_from"],
                },
            },
            "summary": STR,
        },
        ["findings", "summary"],
    ),
}


def tools_for(names: list[str]) -> list[dict]:
    """The tool specs for one Operation, with the evidence-tree slot filled in.

    Exactly one sentence in the tool surface is domain-specific — what the third
    tree holds — so that noun phrase comes from `evidence.md` (ADR 0025) while
    every other word of every description stays in code, where the guards they
    encode cannot be retuned away by a pack author. TOOL_SPECS itself stays a
    module constant with the slot unfilled: `_dispatch`'s `name not in
    TOOL_SPECS` whitelist is a security boundary and must not depend on a file
    read succeeding.
    """
    evidence = load_prompt("evidence")
    specs = []
    for name in names:
        spec = TOOL_SPECS[name]
        description = spec["function"]["description"]
        if "{evidence}" in description:
            spec = {**spec,
                    "function": {**spec["function"],
                                 "description": description.format(evidence=evidence)}}
        specs.append(spec)
    return specs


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

# How many iterations from the end the model is told the budget is nearly spent.
#
# MAX_ITERATIONS is a ceiling the model cannot see, and a model that cannot see
# it does not ration against it. A capable one self-limits anyway; a small local
# one explores until it is cut off and the whole Operation returns "stopped:"
# with nothing to show — measured on qwen3.5-9b, where SEVEN of fourteen pages
# in one verify_all died exactly this way, each after 60 productive tool calls.
# Every one of those runs had findings in hand and no turn left to report them.
#
# So spend the last few turns telling it to land: a partial result is worth
# something and being cut off is worth nothing. The margin needs to be more than
# one turn because the model usually answers a wrap-up with one more tool call
# before it complies.
WRAP_UP_MARGIN = 5


def _wrap_up(required_tool: str | None) -> str:
    """The 'your budget is nearly spent' message, addressed to whatever the
    Operation still owes: the tool it has not called yet, or its final answer."""
    finish = (f"call {required_tool} NOW with what you have established so far"
              if required_tool else "give your final answer NOW")
    return (f"You have about {WRAP_UP_MARGIN} tool calls left before this "
            f"operation is cut off and everything you have found is discarded. "
            f"Stop exploring and {finish}. An incomplete result is worth "
            f"something; being cut off is worth nothing. Do not start a new "
            f"line of investigation.")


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
    for i in range(MAX_ITERATIONS):
        response = client.chat.completions.create(
            model=model, messages=messages, tools=tools,
            temperature=temperature(),
        )
        if not response.choices or response.choices[0] is None:
            error_msg = (
                f"error: LLM returned empty response (no choices). Response: {response}"
            )
            messages.append({"role": "assistant", "content": error_msg})
            return error_msg
        m = response.choices[0].message
        # Once, here, so no branch below can accidentally keep the raw form: a
        # local reasoning model's <think> block is not content (strip_reasoning).
        content = strip_reasoning(m.content)
        if not m.tool_calls:
            messages.append({"role": "assistant", "content": content})
            if required_tool_called and (content or "").strip():
                return content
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
                "content": content,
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
        if i == MAX_ITERATIONS - WRAP_UP_MARGIN:
            messages.append({"role": "user", "content": _wrap_up(required_tool
                                                                 if not required_tool_called
                                                                 else None)})
    # Leave `messages` ending on an assistant turn, not a tool result, so the
    # Router's persistent history stays a valid conversation.
    messages.append({"role": "assistant", "content": stopped})
    return stopped


def _git_dir(evidence_dir) -> Path | None:
    """The .git directory governing evidence_dir, or None if it isn't in a repo."""
    if not evidence_dir:
        return None
    start = Path(evidence_dir).resolve()
    for d in (start, *start.parents):
        if (d / ".git").is_dir():
            return d / ".git"
    return None


def git_head(evidence_dir) -> str:
    """The Evidence Tree's current commit, read straight out of .git (ADR 0018).

    No git binary and no subprocess: ADR 0004 keeps the agent from *mutating*
    git state, and a revision string is a file read. Never an LLM tool — the
    stamp is applied by us, not chosen by the model. Anything unreadable (not a
    repo, a worktree's .git file, a packed ref we can't resolve) is "unknown",
    which is a legitimate stamp: Verify still runs, it just can't say against what.

    Searches upward for .git the way git itself does: EVIDENCE_DIR is usually a
    module or service subdirectory, not the repo root, and a subdirectory is at
    its repository's commit. An evidence tree that is not a repository at all —
    a directory of published policy documents — simply stamps "unknown".
    """
    git = _git_dir(evidence_dir)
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


# Outcomes that assert something about the evidence, and so must carry both
# citations to be believed (ADR 0018: reachability is enforced by the output
# schema, not the prompt). `undetermined` makes no such assertion.
_CITED_OUTCOMES = {"confirmed", "drifted", "unreachable"}


def _enforce_citations(f: dict) -> dict:
    """Downgrade a finding to `undetermined` if it claims an outcome that
    requires citations but does not actually have them. A wrong `confirmed` is
    worse than an honest `undetermined` — the prompt asks the model for both
    fields, but only the schema can make them mandatory.

    Two ways a citation fails. The field can be EMPTY, and it can be filled in
    with the prompt's own "not found in evidence/" — which is the model saying,
    in the citation slot, that there is nothing to cite. Observed live on a 9B:
    `drifted` and `unreachable` findings whose found_at was "not found in
    evidence/". Both are contradictions in terms — drifted means the evidence
    says something ELSE and unreachable means the thing is present but not in
    force, and neither survives the thing being absent. The prompt already says
    absence must be proved by reading rather than by a grep that missed; this is
    that rule made mechanical, because a page marked drift_detected on a claim
    nobody could find sends a human to fix something that may be perfectly fine.
    """
    found_at = str(f.get("found_at", "")).strip()
    reachable_from = str(f.get("reachable_from", "")).strip()
    if f.get("outcome") in _CITED_OUTCOMES and (
        not found_at or not reachable_from or "not found" in found_at.lower()
    ):
        return {**f, "outcome": "undetermined"}
    return f


def _reads_sources(name: str, args: dict) -> bool:
    """Whether this tool call would reach the Raw Sources Tree. `args` is model
    output, so every field is treated as maybe-absent and maybe-not-a-string."""
    if name == "grep":
        return str(args.get("root") or "").strip() == "sources"
    if name in ("read_file", "list_dir"):
        path = str(args.get("path") or "").replace("\\", "/").strip("/")
        return path.split("/")[0] == "sources"
    return False


def clean_findings(findings) -> list[dict] | None:
    """A verification's findings list, normalized, or None if it isn't a list.

    Both routes into a record go through here — the `record_findings` tool call
    and the prose-JSON fallback — so a finding can never be cited-enforced on one
    path and not the other. `findings` is model output either way, including the
    tool path: a schema in a tool spec is a request, not a guarantee.
    """
    if not isinstance(findings, list):
        return None
    return [_enforce_citations(f) for f in findings if isinstance(f, dict)]


def summarize(record: dict) -> str:
    """One human-readable line per verification, for the REPL and for log.md.

    Lives here rather than in the Router because Ingest's own drain (ADR 0027)
    needs it too, and the Router already imports this module.
    """
    if record.get("error"):
        return f"{record.get('page', '?')}: verification failed — {record['error']}"
    findings = record.get("findings", [])
    counts = {o: sum(1 for f in findings if f.get("outcome") == o) for o in okf.OUTCOMES}
    tally = ", ".join(f"{n} {o}" for o, n in counts.items() if n)
    return (f"{record['page']}: {okf.page_status(findings)} "
            f"({tally or 'no findings'}) against {record['commit']}")


class Operations:
    """The agent's four high-level capabilities, uniform across entry points."""

    def __init__(self, prims, client, model: str, auto_verify: bool = True):
        self.prims = prims
        self.client = client
        self.model = model
        # AUTO_VERIFY (ADR 0027). Together with a configured evidence tree it
        # decides whether Ingest is even offered request_verification — the two
        # are different states: no EVIDENCE_DIR means there is nothing to verify
        # against, auto_verify=False means there is and you want cheap ingests.
        self.auto_verify = auto_verify
        # Supersession calls Ingest proposes this run, queued for human
        # confirmation, never applied by the model itself (ADR 0022). Reset at
        # the start of every ingest() call — Router merges it into its own
        # pending_supersessions right after, the same handoff Verify's findings
        # already make into pending_records.
        self.pending_supersessions: list[dict] = []
        # The same two-step shape for Ingest's verification requests (ADR 0027):
        # the model's queued {page, reason} asks, then the records the drain
        # produced from them for the Router to merge. Both reset per ingest().
        self.pending_verifications: list[dict] = []
        self.verification_records: list[dict] = []
        # The findings of the verify() call currently running, delivered by its
        # record_findings tool call. Reset at the top of every verify().
        self._verify_record: dict | None = None

    def _system_prompt(self, operation_prompt: str) -> str:
        parts = [
            load_prompt("conventions"),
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
        """Ingest's write is normal write_file, plus two structured tools that
        are never Primitives methods: record_supersession queues the edit to
        an existing page instead of performing it (ADR 0022), and
        request_verification queues a page to be checked after the loop rather
        than checking it inside one (ADR 0027). Both are the same split — the
        model decides WHAT, deterministic code decides everything else."""
        if name == "request_verification":
            # Never honour a tool this Operation was not offered: a model that
            # hallucinates the call when AUTO_VERIFY is off or no evidence tree
            # exists would otherwise buy a Verify run nobody asked to pay for.
            if not self._may_request_verification():
                return ("error: request_verification is not available — no evidence "
                        "tree is configured, or automatic verification is off")
            self.pending_verifications.append(dict(args))
            return (f"queued: {args.get('page')} will be verified against evidence/ "
                    "when this ingest finishes — not yet run, and its findings need "
                    "human confirmation before they touch the page")
        if name == "record_supersession":
            self.pending_supersessions.append(dict(args))
            return (f"queued: {args.get('old_page')} section {args.get('section')!r} "
                    f"marked superseded by {args.get('new_page')} — pending human "
                    "confirmation, not yet applied")
        return self._dispatch(name, args)

    def _loop(self, operation: str, user_msg: str, tool_names: list[str],
              dispatch=None, required_tool: str | None = None) -> str:
        """Run one Operation. `operation` names its prompt file (ADR 0025) —
        resolved here, per call, so a Domain Pack edit lands on the next turn."""
        messages = [
            {"role": "system", "content": self._system_prompt(load_prompt(operation))},
            {"role": "user", "content": user_msg},
        ]
        return run_tool_loop(
            self.client,
            self.model,
            messages,
            tools_for(tool_names),
            dispatch or self._dispatch,
            required_tool=required_tool,
        )

    def _may_request_verification(self) -> bool:
        """Whether Ingest gets the request_verification tool at all (ADR 0027) —
        it needs both an evidence tree to check against and permission to spend
        an Operation per page doing it."""
        return self.auto_verify and self.prims.evidence_dir is not None

    def ingest(self, source: str) -> str:
        """Integrate a sources/ file or a URL into the wiki."""
        # Fresh accumulator for this Operation's own append_log entries (ticket 14):
        # a write left over from an unrelated earlier flow must never get credited
        # to this ingest's "wrote: ..." line.
        self.prims.reset_writes()
        self.pending_supersessions = []
        self.pending_verifications = []
        self.verification_records = []
        tools = ["read_file", "write_file", "list_dir", "grep", "append_log",
                 "record_supersession"]
        # fetch_url only when the source actually is a URL. Every tool offered
        # is a tool a weak model can pick wrongly, and this is the one it picks
        # wrongly most: handed a sources/ path with fetch_url on the menu, it
        # tries to fetch it, gets an error, and burns iterations recovering.
        if "://" in source:
            tools.append("fetch_url")
        if self._may_request_verification():
            tools.append("request_verification")
        report = self._loop(
            "ingest",
            f"Ingest this source: {source}",
            tools,
            dispatch=self._ingest_dispatch,
            required_tool="write_file",
        )
        # Backstop the LLM's index update: guarantee every new page is cataloged
        # even if the ingest forgot to (or its index write was rejected).
        added = ensure_index_entries(self.prims)
        if added:
            report += "\n\n[index] added missing catalog entries: " + ", ".join(added)
        # Pages written mid-run are link targets now; say so if any link isn't.
        report += _dangling_note(refresh_stored_links(self.prims.store))
        return report + self._drain_verification_requests()

    def _drain_verification_requests(self) -> str:
        """Run the verifications Ingest asked for, once the ingest is settled
        (ADR 0027), and return their lines for the operator's report.

        Deliberately LAST in the tail, after ensure_index_entries and
        refresh_stored_links: this is the only step here that costs an LLM
        Operation per page, and it should read each page in the state a human
        will actually see it — catalogued, with its cross-links pointing where
        they finally point — rather than a state the next deterministic step is
        about to change. Verify is read-only, so nothing after it needs re-running.

        The records are left on `self.verification_records` for the Router to
        merge into its human-gated apply queue; nothing here writes a finding
        onto a page. Auto-applying while unattended is exactly the authority
        this project has declined at every prior turn.
        """
        lines = []
        known = set(self.prims.store.walk())
        for request in self.pending_verifications:
            rel = okf.page_rel(request.get("page"))
            if not rel or any(r["page"] == rel for r in self.verification_records):
                continue  # a page asked for twice is still one Verify Operation
            if rel not in known:
                # A page the model narrated but never wrote (ADR 0024) must not
                # buy a paid Operation to discover it isn't there.
                lines.append(f"{rel}: skipped — no such page in the wiki")
                continue
            reason = str(request.get("reason", "")).strip() or "no reason given"
            record = self.verify(rel)
            self.verification_records.append(record)
            line = summarize(record)
            # `reason` is read by no code path (ADR 0027) — it rides in both the
            # operator's report and log.md so a judgment call the model made
            # leaves a trace someone can read and tune.
            lines.append(f"{line}\n  requested because: {reason}")
            if record.get("summary"):
                lines.append(f"  {record['summary']}")
            self.prims.append_log(f"Verification (requested by ingest — {reason}): {line}")
        if not lines:
            return ""
        return ("\n\n[verify] requested by this ingest, pending your confirmation:\n"
                + "\n".join(lines))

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
        answer = self._loop("query", question, ["read_file", "list_dir", "grep"],
                            required_tool="read_file")
        # is_answer, not truthiness: a "stopped: ..." sentinel is a non-empty
        # string, and rendering it into an HTML page and popping a browser
        # window says "here is your answer" about a run that produced none.
        if open_browser and is_answer(answer):
            webbrowser.open(render_answer_html(answer, self.prims.store).as_uri())
        return answer

    def _verify_dispatch(self, name: str, args: dict) -> str:
        """Verify's one non-Primitives tool: `record_findings` is how the
        verification ENDS, not something it does to the wiki. Read-only still —
        it stashes the record for the human-gated apply step, exactly like
        record_supersession queues rather than performs (ADR 0018, ADR 0022).

        Also the one place `sources/` is closed off. Verify checks the wiki
        against the Evidence Tree; the raw sources are the documents the page
        was written FROM, so a page checked against them is checked against
        itself. Measured on qwen3.5-9b: two pages came back `active` with every
        citation pointing at a .docx in sources/ — seven confirmations that
        confirmed nothing, which is the exact outcome the prompt calls far worse
        than an honest undetermined. Closed by tool rather than by prompt, the
        same way Query is read-only by tool omission: the prompt already said
        evidence/ and the model went to sources/ anyway.
        """
        if name != "record_findings":
            if _reads_sources(name, args):
                return ("error: Verify cannot read sources/ — those are the documents "
                        "this page was written from, so checking the page against them "
                        "proves nothing. Check it against evidence/ instead, and if a "
                        "claim cannot be settled there, say `undetermined`.")
            return self._dispatch(name, args)
        findings = clean_findings(args.get("findings"))
        if findings is None:
            return ("error: `findings` must be a JSON array of finding objects — "
                    "resend this call")
        self._verify_record = {"findings": findings,
                               "summary": str(args.get("summary") or "")}
        return (f"recorded {len(findings)} finding(s) — the verification is done. "
                "Reply with the one-line summary as plain text and stop.")

    def verify(self, page: str) -> dict:
        """Check one page's claims against the Evidence Tree (ADR 0018/0026).
        Read-only: the returned record is applied by a separate deterministic
        step, never by the model. One page per call so the budget is per-page.

        The record comes back as a `record_findings` tool call rather than as a
        JSON object in the final message. Same schema, but a tool call is the
        one output an OpenAI-compatible server will constrain to a shape, and
        "reply with ONE JSON object and no other text" — after a 60-iteration
        exploration — is exactly the instruction a small local model drops.
        `required_tool` is what makes it non-optional: a model that narrates its
        findings gets the same nudge Ingest gives one that narrates a write.
        """
        rel = okf.page_rel(page)
        commit = git_head(self.prims.evidence_dir)
        self._verify_record = None
        raw = self._loop("verify", f"Verify this page: wiki/{rel}",
                         ["read_file", "list_dir", "grep", "record_findings"],
                         dispatch=self._verify_dispatch,
                         required_tool="record_findings")
        # The tool call IS the record. A "stopped:" raw after it landed is fine —
        # the findings are in, and the closing sentence the model still owed us
        # is nothing to fail a verification over.
        record = self._verify_record or {
            "error": "the model never called record_findings", "raw": raw}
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
        rel = okf.page_rel(path)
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
            "lint", user_msg,
            ["read_file", "write_file", "list_dir", "grep", "append_log"],
            dispatch=self._lint_dispatch,
        )
        # Lint's whole job is adding cross-links, so re-point them all.
        return report + _dangling_note(refresh_stored_links(self.prims.store))
