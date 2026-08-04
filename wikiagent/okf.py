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
# [title](/path/page.md) or [title](path/page.md), optionally with a #fragment.
# Also matches an external https://.../x.md link syntactically — callers that
# need to tell the two apart check the captured group for "://" or membership
# in a known-pages set.
#
# The match deliberately STOPS at the end of the path — before any "#fragment"
# and before the closing ")". That keeps `findall` yielding bare page paths (two
# callers do set-membership on them) while letting `sub` rewrite an href without
# eating the anchor, which used to make an anchored link unrewritable and so
# dead on the xWiki backend (ADR 0021). Consequence for every substitution:
# emit "](<new href>" with NO closing paren — the original ")" and any fragment
# sit outside the match and survive verbatim.
LINK_RE = re.compile(r"\]\(/?([^)\s#]+\.md)(?=[)#])")

# The same links, matched WHOLE — label included — for the one caller that must
# rewrite a link into something that is not a link (XWikiStore de-links a target
# the bundle does not hold, ADR 0024). LINK_RE starts at "](" and so cannot see
# the label. Groups: (label, href, fragment-or-None). Kept separate rather than
# folded into LINK_RE because two callers rely on `LINK_RE.findall` yielding bare
# href strings, which a second capture group would turn into tuples.
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(/?([^)\s#]+\.md)(#[^)\s]*)?\)")

# A cross-link written with the TOOL path form instead of the bundle-relative
# one (`](/wiki/services/x.md)` for `](/services/x.md)`). The distinction is
# spelled out in OKF_CONVENTIONS and models still mix it up — and every consumer
# compares hrefs against `store.walk()`, which yields `services/x.md`, so the
# mismatch is silent and total: the page is treated as one the bundle does not
# hold even though it is right there.
_TOOL_PATH_LINK_RE = re.compile(r"\]\(/?wiki/")


def normalize_links(text: str) -> str:
    """Rewrite tool-path cross-links into the bundle-relative form.

    Applied at every point model-authored markdown enters the system: on write
    (so storage is canonical) AND on render (a Query answer is displayed without
    ever being written, so the write-time fixup never saw it — which made a link
    to a page that exists render as a dead `file:///wiki/...md` href).
    """
    return _TOOL_PATH_LINK_RE.sub("](/", text)


def _dump_frontmatter(fm: dict) -> str:
    """YAML for a frontmatter block, on one line per value.

    `width` is the point of this helper. At PyYAML's default (80) a long plain
    scalar is wrapped onto a continuation line indented by two spaces — and
    `source_docs` provenance strings are long by design (ADR 0019). That
    indentation is the only load-bearing whitespace this project's frontmatter
    ever has, and `clean_frontmatter` used to strip it, leaving YAML that no
    longer parsed: a verified page silently lost its `status` and so its index
    badge. Never wrapping means the case cannot arise on anything we write.
    """
    return yaml.safe_dump(fm, sort_keys=False, allow_unicode=True,
                          width=2 ** 20).strip()


def clean_frontmatter(text: str) -> str:
    """Sanitize a leading OKF frontmatter block against stray tabs/spaces that
    make it unparseable: strips whitespace before the opening `---`, and any
    leading indentation on the lines inside it **only when the block does not
    already parse**. This project's frontmatter is flat scalars/lists (see
    OKF_CONVENTIONS), so indentation is normally LLM noise — but not always:
    YAML indents the continuation of a wrapped scalar, and de-indenting that
    turns valid frontmatter into invalid frontmatter. Repair only what is
    actually broken; anything that parses is left byte-for-byte alone.
    Pages with no frontmatter block pass through untouched."""
    stripped = text.lstrip(" \t\r\n")
    if not stripped.startswith("---\n"):
        return text
    end = stripped.find("\n---\n", 4)
    if end == -1:
        return text
    block, body = stripped[4:end + 1], stripped[end + 5:]
    try:
        yaml.safe_load(block)
    except yaml.YAMLError:
        block = "\n".join(line.lstrip(" \t") for line in block.splitlines()) + "\n"
    return f"---\n{block.rstrip(chr(10))}\n---\n{body}"


def page_rel(path) -> str:
    """A wiki page path in the one form every consumer compares against:
    bundle-relative, forward slashes, no `wiki/` prefix and no leading slash.

    Model output reaches us as `wiki/services/x.md`, `/services/x.md` and
    `services\\x.md` interchangeably, and every one of them has to match what
    `store.walk()` yields. One place to normalize, so five call sites cannot
    drift apart on which of those they handle.
    """
    return str(path or "").replace("\\", "/").strip("/").removeprefix("wiki/")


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


# ADR 0023 part B: a page with no `status` key at all gets no badge (bare) —
# it means Verify has never touched the page, a different fact from
# `unverified` (Verify ran, could not determine), which does get one.
STATUS_BADGE = {"active": "\U0001F7E2", "drift_detected": "\U0001F534",
                "unverified": "\U0001F7E1", "deprecated": "⚫"}


def index_entry(rel: str, text: str) -> str:
    """One `index.md` catalog line for a page, from its frontmatter (OKF §7):
    `* [emoji] [Title](/path) - description`. Title/description fall back to
    the filename when absent so the entry is always well-formed. The emoji
    badge (ADR 0023) reflects frontmatter `status`, and is omitted entirely
    when `status` is absent rather than shown as a false "unverified"."""
    fm, _ = parse_frontmatter(text)
    fm = fm or {}
    title = str(fm.get("title") or Path(rel).stem).strip()
    desc = str(fm.get("description") or "").strip()
    badge = STATUS_BADGE.get(str(fm.get("status") or ""))
    line = f"* {badge} [{title}](/{rel})" if badge else f"* [{title}](/{rel})"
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


# A `path:line` citation embedded in a found_at/reachable_from string, e.g.
# "evidence/PaymentService.java:47" or "evidence/leave-policy.md:12". A field
# that names no such pair (an "unreachable" statement, "not found in evidence/")
# has nothing to excerpt — that is not a bad citation, just not one.
_CITATION_RE = re.compile(r"([^\s:]+\.\w+):(\d+)")
EXCERPT_WINDOW = 3  # lines of context on each side of the cited line (ticket 08)

# How many findings on one page carry an inline evidence excerpt. Each excerpted
# finding shows up to two — found_at and reachable_from — so this is a ceiling of
# roughly eight code blocks per page.
#
# Measured on a real run: one page came back with thirty, which buries the
# documentation the page exists to be under a partial copy of the source tree.
# The cap only decides what is QUOTED; every finding still prints its
# `path:line`, so nothing becomes unverifiable — a reader who wants the twelfth
# excerpt opens the file.
MAX_EXCERPT_FINDINGS = 4


def _excerpted(findings: list[dict], limit: int) -> set[int]:
    """Indices of the findings whose citations get an inline excerpt.

    Drift first, deliberately, and not in document order. The excerpt exists to
    put the contradicting code in front of a reader, so spending the budget in
    order would quote four confirmations and drop the single `drifted` finding
    the whole verification is about. `sorted` is stable, so within each group the
    page's own order survives.
    """
    order = sorted(range(len(findings)),
                   key=lambda i: findings[i].get("outcome") not in SUPERSEDING)
    return set(order[:limit])


def _evidence_excerpt(evidence_dir: Path | None, citation: str) -> str:
    """A fenced, indented excerpt of the lines around `citation`'s `path:line`
    under `evidence_dir`, or an explicit "(excerpt unavailable ...)" marker if
    the citation names a file:line that doesn't resolve (ADR 0023: degrade
    visibly, never silently — the finding itself is never dropped or changed).
    "" if `citation` names no file:line at all, or no evidence tree is
    configured."""
    m = _CITATION_RE.search(citation)
    if not m or evidence_dir is None:
        return ""
    # Citations echo the tool surface's virtual "evidence/..." paths (Primitives
    # prefixes every evidence/ hit that way); evidence_dir is the real on-disk
    # root those paths are relative TO, one level below the "evidence/" prefix.
    rel_path, line = m.group(1).removeprefix("evidence/"), int(m.group(2))
    try:
        # The citation is model output, so it is a path the sandbox has to check
        # like any other: `evidence/../../secrets.env:1` resolves outside the
        # Evidence Tree, and this is the one read not going through Primitives.
        root = Path(evidence_dir).resolve()
        target = (root / rel_path).resolve()
        if target != root and root not in target.parents:
            return "    (excerpt unavailable — citation points outside evidence/)\n"
        text = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # An evidence tree may hold binary documents (.docx, ADR 0020); reading
        # them as text is Primitives' job, not ours, and this excerpt is a
        # convenience. Before UnicodeDecodeError (a ValueError) had its own
        # branch it was reported as "line not found", which is a lie about why.
        return "    (excerpt unavailable — cited file is not plain text)\n"
    except (OSError, ValueError):
        return "    (excerpt unavailable — line not found)\n"
    src_lines = text.splitlines()
    if not (1 <= line <= len(src_lines)):
        return "    (excerpt unavailable — line not found)\n"
    lo, hi = max(1, line - EXCERPT_WINDOW), min(len(src_lines), line + EXCERPT_WINDOW)
    fence = Path(rel_path).suffix.lstrip(".")
    body = "\n".join(f"    {ln}" for ln in src_lines[lo - 1:hi])
    return f"    ```{fence}\n{body}\n    ```\n"


def render_verification(findings: list[dict], *, commit: str, when: str,
                        status: str, evidence_dir: Path | None = None) -> str:
    """The `# Verification` section body (ADR 0019): one bullet block per
    finding, each carrying both mandatory citations. When `evidence_dir` is
    given, the found_at/reachable_from citations also carry an embedded excerpt
    of the actual cited lines (ADR 0023)."""
    lines = [
        VERIFICATION_HEADING,
        "",
        f"Verified **{when}** against `evidence/` at commit `{commit}`. "
        f"Page status: **{status}**.",
        "",
    ]
    excerpted = _excerpted(findings, MAX_EXCERPT_FINDINGS)
    quoted: set[int] = set()  # findings that actually rendered an excerpt
    for n, f in enumerate(findings):
        lines.append(f"- **{f.get('outcome', 'undetermined')}** — "
                     f"\"{str(f.get('claim', '')).strip()}\"")
        supersedes = f.get("outcome") in SUPERSEDING
        for label, key in (("documented behaviour found at", "found_at"),
                           ("reachable from", "reachable_from"),
                           ("what the evidence says instead", "code_says"),
                           ("supersedes section" if supersedes
                            else "concerns section", "section")):
            value = str(f.get(key, "")).strip()
            if not value:
                continue
            lines.append(f"  - {label}: {value}")
            if key in ("found_at", "reachable_from") and n in excerpted:
                excerpt = _evidence_excerpt(evidence_dir, value)
                if excerpt:
                    lines.append(excerpt.rstrip("\n"))
                    quoted.add(n)
    # Counted from what was actually rendered, never from the budget. A page
    # whose findings are all `undetermined` cites no file:line at all, so it
    # quotes nothing — and announcing "excerpts shown for 4 of 6 findings" over
    # a page with no code on it is the note lying about its own page.
    if quoted and len(excerpted) < len(findings):
        # Said out loud, because a reader who sees code under some findings and
        # not others should know that is a display budget and not a claim that
        # the rest are unevidenced.
        lines += ["", f"_Code excerpts shown for {len(quoted)} of "
                      f"{len(findings)} findings (drift first); the rest cite "
                      f"`path:line` only._"]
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


# Both tags this function ever applies (ADR 0018's [DEPRECATED], ADR 0022's
# [SUPERSEDED]) — independent facts a heading can carry at once, so matching a
# heading against its plain section name must see past whichever the OTHER one
# already prefixed, without ever dropping it.
_HEADING_TAGS = ("[DEPRECATED]", "[SUPERSEDED]")


def _prefix_heading(body: str, sections: set[str], tag: str) -> str:
    """Prefix each named heading with `tag` — an exact-match string operation,
    never a rewrite of the prose underneath it (ADR 0019). Shared by Verify's
    `[DEPRECATED]` (drift) and Ingest's `[SUPERSEDED]` (ADR 0022)."""
    out = []
    for line in body.splitlines():
        raw = line.lstrip("#").strip()
        text = raw
        for other in _HEADING_TAGS:
            if text.startswith(other + " "):
                text = text[len(other):].strip()
        if line.startswith("#") and text in sections and tag not in line:
            hashes = line[: len(line) - len(line.lstrip("#"))]
            line = f"{hashes} {tag} {raw}"
        out.append(line)
    return "\n".join(out)


def apply_findings(text: str, findings: list[dict], *, commit: str,
                   evidence_dir: Path | None = None) -> str:
    """Write a Verify record onto a page, deterministically (ADR 0018/0019).

    Three string operations and no judgment: set the frontmatter keys, replace
    the `# Verification` section, prefix superseded headings with [DEPRECATED].
    Existing prose is never reworded or removed — the superseded claim stays on
    the page verbatim, which is the whole point of the representation.

    Every other frontmatter key the page already carries is preserved, which is
    how ADR 0019's `source_docs` provenance survives a re-verify: Ingest writes
    it once from the source document, and Verify never has to know about it.

    `evidence_dir`, when given, is the Evidence Tree Verify checked against —
    passed through so the Verification section can embed an excerpt beside each
    citation (ADR 0023). Omitted, citations render as before this ADR: plain
    `path:line` text with no excerpt attempted.
    """
    fm, body = parse_frontmatter(text)
    fm = dict(fm) if fm else {"type": "Concept"}
    status = page_status(findings)
    now = datetime.now(timezone.utc)
    when = now.strftime("%Y-%m-%d")
    fm["status"] = status
    fm["verified_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    fm["verified_against"] = commit
    body = _prefix_heading(body, {str(f["section"]).strip() for f in findings
                                  if f.get("outcome") in SUPERSEDING
                                  and str(f.get("section", "")).strip()},
                           "[DEPRECATED]")
    body = _replace_section(
        body, VERIFICATION_HEADING,
        render_verification(findings, commit=commit, when=when, status=status,
                            evidence_dir=evidence_dir))
    # sort_keys=False keeps the page's original key order; new keys land at the end.
    header = _dump_frontmatter(fm)
    return f"---\n{header}\n---\n\n{body.lstrip()}"


SUPERSEDED_TAG = "[SUPERSEDED]"


def apply_supersession(old_text: str, section: str, *, new_page: str) -> str:
    """Mark one section of an existing, already-published page as superseded
    by a newer one (ADR 0022), deterministically — a sibling to `apply_findings`.
    Two string operations: prefix the named heading `[SUPERSEDED]`, set the
    flat frontmatter pointer `superseded_by`. `status` is untouched — this is
    orthogonal to Verify's drift signal, not a fourth status value. Existing
    prose is never reworded or removed, same as `apply_findings`."""
    fm, body = parse_frontmatter(old_text)
    fm = dict(fm) if fm else {"type": "Concept"}
    fm["superseded_by"] = new_page
    body = _prefix_heading(body, {section.strip()}, SUPERSEDED_TAG)
    header = _dump_frontmatter(fm)
    return f"---\n{header}\n---\n\n{body.lstrip()}"


def mark_supersedes(new_text: str, *, old_page: str) -> str:
    """Set the flat frontmatter pointer `supersedes` on the newer page (ADR
    0022) — the other direction of the same relationship. A pure frontmatter-key
    set; the page's body (authored by the model via write_file) is untouched."""
    fm, body = parse_frontmatter(new_text)
    fm = dict(fm) if fm else {"type": "Concept"}
    fm["supersedes"] = old_page
    header = _dump_frontmatter(fm)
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
    header = _dump_frontmatter(fm)
    return f"---\n{header}\n---\n\n{body.rstrip()}\n"
