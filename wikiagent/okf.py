"""OKF v0.1 conformance checks (spec §9) and the deterministic
wrap-with-frontmatter used when a human files a Query answer (ADR 0006).
"""

import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

RESERVED = {"index.md", "log.md"}
# Exempt from concept-page conformance: the reserved catalog/history files plus
# the wiki-conventions doc (AGENTS.md), which is prose guidance, not a concept.
CONFORMANCE_EXEMPT = RESERVED | {"AGENTS.md"}

# The OKF cross-link convention (bundle-relative, optionally leading-/):
# [title](/path/page.md) or [title](path/page.md). Also matches an external
# https://.../x.md link syntactically — callers that need to tell the two
# apart check the captured group for "://" or membership in a known-pages set.
LINK_RE = re.compile(r"\]\(/?([^)\s]+\.md)\)")


def clean_frontmatter(text: str) -> str:
    """Sanitize a leading OKF frontmatter block against stray tabs/spaces that
    make it unparseable: strips whitespace before the opening `---` and any
    leading indentation on the lines inside it. This project's frontmatter is
    always flat scalars/lists (see OKF_CONVENTIONS), so no indentation there
    is ever meaningful — a leading tab/space is always LLM noise, never intent.
    Pages with no frontmatter block pass through untouched."""
    stripped = text.lstrip(" \t\r\n")
    if not stripped.startswith("---\n"):
        return text
    end = stripped.find("\n---\n", 4)
    if end == -1:
        return text
    fm = "\n".join(line.lstrip(" \t") for line in stripped[4:end + 1].splitlines())
    body = stripped[end + 5:]
    return f"---\n{fm}\n---\n{body}"


def parse_frontmatter(text: str):
    """Return (frontmatter dict or None, body)."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return None, text
    try:
        fm = yaml.safe_load(text[4:end + 1])
    except yaml.YAMLError:
        return None, text
    return (fm if isinstance(fm, dict) else None), text[end + 5:]


def check_page(text: str) -> list[str]:
    """Problems making a concept document non-conformant (OKF §9)."""
    fm, _ = parse_frontmatter(text)
    if fm is None:
        return ["no parseable YAML frontmatter block"]
    type_ = fm.get("type")
    if not (isinstance(type_, str) and type_.strip()):
        return ["frontmatter has no non-empty 'type' field"]
    return []


def check_pages(pages: dict[str, str]) -> list[str]:
    """Conformance problems across {relpath: text}, as 'path: problem' lines."""
    problems = []
    for rel in sorted(pages):
        if Path(rel).name in CONFORMANCE_EXEMPT:
            continue
        problems += [f"{rel}: {msg}" for msg in check_page(pages[rel])]
    return problems


def concept_pages(store) -> list[str]:
    """Every page in the bundle that is a concept — i.e. everything except the
    reserved catalog/history files and the wiki-conventions doc. Sorted, so
    callers that iterate it (indexing, verify_all) are deterministic."""
    return sorted(p for p in store.walk()
                  if p.endswith(".md") and Path(p).name not in CONFORMANCE_EXEMPT)


def check_bundle(root: Path) -> list[str]:
    """Conformance problems across a bundle on disk, as 'path: problem' lines."""
    root = Path(root)
    pages = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
             for p in root.rglob("*.md")}
    return check_pages(pages)


def index_entry(rel: str, text: str) -> str:
    """One `index.md` catalog line for a page, from its frontmatter (OKF §7):
    `* [Title](/path) - description`. Title/description fall back to the filename
    when absent so the entry is always well-formed."""
    fm, _ = parse_frontmatter(text)
    fm = fm or {}
    title = str(fm.get("title") or Path(rel).stem).strip()
    desc = str(fm.get("description") or "").strip()
    line = f"* [{title}](/{rel})"
    return f"{line} - {desc}" if desc else line


VERIFICATION_HEADING = "# Verification"
OUTCOMES = ("confirmed", "drifted", "unreachable", "undetermined")
# Worst-wins (ADR 0019): one bad finding is never averaged away by good ones.
_STATUS_RANK = {"active": 0, "unverified": 1, "drift_detected": 2}
_OUTCOME_STATUS = {
    "confirmed": "active",
    "undetermined": "unverified",
    "drifted": "drift_detected",
    "unreachable": "drift_detected",
}


# The outcomes that supersede what a page says, and so earn its heading a
# [DEPRECATED] prefix. `confirmed` and `undetermined` must never be in here: a
# finding naming its section says which heading it CONCERNS, not that the
# heading is stale, and marking a still-true section stale would collapse
# `confirmed` into `drifted` — the conflation ADR 0018's four outcomes exist to
# prevent, and the one that would deface a page that is right.
SUPERSEDING = ("drifted", "unreachable")


def page_status(findings: list[dict]) -> str:
    """Roll findings up to one page status, worst-wins (ADR 0019).

    A page with four confirmed findings and one undetermined is `unverified`,
    not `active`: "mostly checked" is not checked, and an audit tool that
    rounds in its own favour is the thing this design exists to avoid.
    `deprecated` is never produced here — that stays a human judgment.
    """
    if not findings:
        return "unverified"
    return max((_OUTCOME_STATUS.get(f.get("outcome", ""), "unverified")
                for f in findings), key=lambda s: _STATUS_RANK[s])


def render_verification(findings: list[dict], *, commit: str, when: str,
                        status: str) -> str:
    """The `# Verification` section body (ADR 0019): one bullet block per
    finding, each carrying both mandatory citations."""
    lines = [
        VERIFICATION_HEADING,
        "",
        f"Verified **{when}** against `code/` at commit `{commit}`. "
        f"Page status: **{status}**.",
        "",
    ]
    for f in findings:
        lines.append(f"- **{f.get('outcome', 'undetermined')}** — "
                     f"\"{str(f.get('claim', '')).strip()}\"")
        supersedes = f.get("outcome") in SUPERSEDING
        for label, key in (("documented behaviour found at", "found_at"),
                           ("reachable from", "reachable_from"),
                           ("what the code does instead", "code_says"),
                           ("supersedes section" if supersedes
                            else "concerns section", "section")):
            value = str(f.get(key, "")).strip()
            if value:
                lines.append(f"  - {label}: {value}")
    return "\n".join(lines) + "\n"


def _replace_section(body: str, heading: str, block: str) -> str:
    """Replace a top-level section (heading → next top-level heading) with
    `block`, appending it if the heading is absent. Replacing wholesale is what
    keeps re-verification idempotent — appending would silt the page up with
    stale reports (ADR 0019)."""
    lines = body.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip() == heading), None)
    if start is None:
        return body.rstrip("\n") + "\n\n" + block
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("# ")), len(lines))
    kept = lines[:start] + block.splitlines() + [""] + lines[end:]
    return "\n".join(kept).rstrip("\n") + "\n"


def _mark_deprecated(body: str, sections: set[str]) -> str:
    """Prefix each named heading with `[DEPRECATED] ` — an exact-match string
    operation, never a rewrite of the prose underneath it (ADR 0019)."""
    out = []
    for line in body.splitlines():
        text = line.lstrip("#").strip()
        if line.startswith("#") and text in sections and "[DEPRECATED]" not in line:
            hashes = line[: len(line) - len(line.lstrip("#"))]
            line = f"{hashes} [DEPRECATED] {text}"
        out.append(line)
    return "\n".join(out)


def apply_findings(text: str, findings: list[dict], *, commit: str) -> str:
    """Write a Verify record onto a page, deterministically (ADR 0018/0019).

    Three string operations and no judgment: set the frontmatter keys, replace
    the `# Verification` section, prefix superseded headings with [DEPRECATED].
    Existing prose is never reworded or removed — the superseded claim stays on
    the page verbatim, which is the whole point of the representation.

    Every other frontmatter key the page already carries is preserved, which is
    how ADR 0019's `source_docs` provenance survives a re-verify: Ingest writes
    it once from the source document, and Verify never has to know about it.
    """
    fm, body = parse_frontmatter(text)
    fm = dict(fm) if fm else {"type": "Concept"}
    status = page_status(findings)
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    fm["status"] = status
    fm["verified_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fm["verified_against"] = commit
    body = _mark_deprecated(body, {str(f["section"]).strip() for f in findings
                                   if f.get("outcome") in SUPERSEDING
                                   and str(f.get("section", "")).strip()})
    body = _replace_section(
        body, VERIFICATION_HEADING,
        render_verification(findings, commit=commit, when=when, status=status))
    # sort_keys=False keeps the page's original key order; new keys land at the end.
    header = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{header}\n---\n\n{body.lstrip()}"


def wrap_frontmatter(body: str, *, type: str, title: str,
                     description: str = "", tags: list[str] | None = None) -> str:
    """Deterministically wrap a body as a conformant OKF concept document."""
    fm: dict = {"type": type, "title": title}
    if description:
        fm["description"] = description
    if tags:
        fm["tags"] = tags
    fm["timestamp"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{header}\n---\n\n{body.rstrip()}\n"
