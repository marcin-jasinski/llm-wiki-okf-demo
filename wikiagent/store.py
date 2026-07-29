"""Wiki Store: the pluggable storage seam behind the file primitives (ADR 0011).

Paths are bundle-relative POSIX strings ("tables/orders.md"). The xWiki store
implements this same interface over MCP, mapping each path to an xWiki page per
ADR 0012.
"""

import posixpath
import re
from pathlib import Path
from typing import List, Optional, Protocol
from urllib.parse import quote, unquote

from wikiagent import okf
from wikiagent.okf import LINK_RE, MD_LINK_RE

_ANY_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")

# A link XWikiStore de-linked on write (ADR 0024): the label stays visible text,
# the target rides in HTML comments either side of it. xWiki's markdown passes a
# comment through into the rendered HTML, where a browser shows nothing — so the
# reader sees clean prose, no <a> is emitted, and `read` can still reconstruct
# the link exactly. Verified in paragraph, list-item and table-cell context.
_DELINK_FMT = "<!--okf-link:{href}-->{label}<!--/okf-link-->"
_DELINKED_RE = re.compile(r"<!--okf-link:([^>]+?)-->(.*?)<!--/okf-link-->", re.S)


def _to_xwiki_markdown(text: str) -> str:
    """Fence OKF `---` frontmatter as a ```yaml code block (ADR 0016): xWiki's
    CommonMark renderer otherwise turns a bare `---` into a <hr>/setext heading
    instead of showing it as metadata. Reversed by `_from_xwiki_markdown` on
    read, so every other layer still sees plain `---` frontmatter."""
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---\n", 4)
    if end == -1:
        return text
    fm, body = text[4:end + 1], text[end + 5:]
    return f"```yaml\n{fm}```\n{body}"


def _from_xwiki_markdown(text: str) -> str:
    """Inverse of `_to_xwiki_markdown`."""
    if not text.startswith("```yaml\n"):
        return text
    end = text.find("\n```\n", 8)
    if end == -1:
        return text
    fm, body = text[8:end + 1], text[end + 5:]
    return f"---\n{fm}---\n{body}"


class LocalStore:
    """Wiki Store over a local directory (WIKI_DIR)."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def _abs(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ValueError(f"path escapes the wiki: {rel}")
        return p

    def read(self, rel: str) -> str:
        return self._rewrite_links_in(
            self._abs(rel).read_text(encoding="utf-8"), rel)

    def write(self, rel: str, content: str) -> None:
        p = self._abs(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self._rewrite_links_out(content, rel), encoding="utf-8")

    @staticmethod
    def _rewrite_links_out(content: str, rel: str) -> str:
        """Store a cross-link as a path relative to the page holding it (ADR
        0021). The OKF bundle-relative form (`/services/x.md`) is what every
        other layer sees, but no markdown renderer resolves a leading slash
        against the bundle root — an editor or a GitHub preview of the bundle
        resolves it against the filesystem or web root, where nothing is. So on
        disk the link becomes `services/x.md` / `../runbooks/x.md`, which is
        what a renderer can actually follow. Reversed by `_rewrite_links_in`.
        External (`://`) links are left alone, same rule as XWikiStore."""
        base = posixpath.dirname(rel) or "."

        def repl(m: re.Match) -> str:
            href = m.group(1)
            if "://" in href:
                return m.group(0)
            return "](" + posixpath.relpath(href, base)

        return LINK_RE.sub(repl, content)

    @staticmethod
    def _rewrite_links_in(content: str, rel: str) -> str:
        """Inverse of `_rewrite_links_out`. A link that already carries a
        leading slash is bundle-relative as stored (a hand-authored bundle from
        before this change) and is passed through untouched — `_rewrite_links_out`
        never emits one, so the slash is an unambiguous marker."""
        base = posixpath.dirname(rel)

        def repl(m: re.Match) -> str:
            href = m.group(1)
            if "://" in href or m.group(0).startswith("](/"):
                return m.group(0)
            return "](/" + posixpath.normpath(posixpath.join(base, href))

        return LINK_RE.sub(repl, content)

    def list(self, rel: str = "") -> list[str]:
        """One directory level: file names, subdirectories with a '/' suffix."""
        entries = []
        for child in sorted(self._abs(rel).iterdir()):
            entries.append(child.name + "/" if child.is_dir() else child.name)
        return entries

    def walk(self) -> List[str]:  # typing.List: the list() method shadows the builtin here
        """All file paths in the store, bundle-relative."""
        return sorted(
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file()
        )

    def page_url(self, rel: str) -> Optional[str]:
        """No live URL for a page on disk — the answer renderer renders it locally instead."""
        return None


class PageClient(Protocol):
    """The generic xWiki page operations XWikiStore drives (over MCP).

    Injecting this is the test seam: real code passes the MCP-backed client
    (xwiki_client.make_page_client), tests pass an in-memory fake.
    """

    def get(self, spaces: list[str], name: str) -> Optional[str]: ...
    def put(self, spaces: list[str], name: str, content: str,
            title: str = "") -> None: ...
    def delete(self, spaces: list[str], name: str) -> None: ...
    def list_all(self, spaces: list[str]) -> list[tuple[list[str], str]]: ...


class XWikiStore:
    """Wiki Store over an xWiki space, via a page-level MCP client (ADR 0011).

    OKF↔page mapping (ADR 0012): a bundle-relative "a/b/c.md" is the terminal
    page `c` under nested spaces [root, a, b]; content is stored verbatim.
    """

    def __init__(self, client: PageClient, space: str, base_url: str = ""):
        self.client = client
        self.space = space
        self.base_url = base_url.rstrip("/")
        self._walk_cache: Optional[List[str]] = None

    def page_url(self, rel: str) -> Optional[str]:
        """Live xWiki view URL for a page (ADR 0012's path<->space mapping, ADR 0015)."""
        spaces, name = self._to_ref(rel)
        return self.base_url + "/bin/view/" + "/".join(
            quote(part, safe="") for part in [*spaces, name])

    def _to_ref(self, rel: str) -> tuple[list[str], str]:
        rel = rel.replace("\\", "/").strip("/")
        if not rel.endswith(".md"):
            raise ValueError(f"xWiki store holds .md pages only: {rel}")
        *dirs, fname = rel.split("/")
        return [self.space, *dirs], fname.removesuffix(".md")

    def _from_ref(self, spaces: list[str], name: str) -> str:
        return "/".join([*spaces[1:], name]) + ".md"  # spaces[0] is the root space

    def read(self, rel: str) -> str:
        # ponytail: no per-Operation content cache yet (ADR 0011 §grep names one);
        # O(pages) REST GETs is fine at demo scale, add a write-invalidated cache
        # if a real bundle makes grep slow.
        spaces, name = self._to_ref(rel)
        content = self.client.get(spaces, name)
        if content is None:
            raise FileNotFoundError(rel)
        return self._rewrite_links_in(_from_xwiki_markdown(content))

    def write(self, rel: str, content: str) -> None:
        spaces, name = self._to_ref(rel)
        # The OKF `title:` is what a reader should see; xWiki's page title used
        # to default to the slug, so a wiki of "payments_oncall_runbook" headings
        # was all anyone ever saw and `title:` only surfaced in index.md. Read it
        # before _to_xwiki_markdown fences the frontmatter. No frontmatter (or no
        # title) falls back to the slug, which is index.md/log.md and is correct.
        fm, _ = okf.parse_frontmatter(content)
        title = str((fm or {}).get("title") or "").strip()
        # `| {rel}`: the page being written is about to exist, so a self-link
        # (or a link from a page to itself via the sweep) is not a dead target.
        existing = self.walk()
        content = self._rewrite_links_out(_to_xwiki_markdown(content),
                                          set(existing) | {rel})
        self.client.put(spaces, name, content, title)
        if rel not in existing:
            self._walk_cache = None  # a new page changes what links resolve

    def _rewrite_links_out(self, content: str, known: set[str]) -> str:
        """Point a bundle-relative `.md` cross-link at the target's live xWiki
        URL (ADR 0017): a raw '.md' href has nothing to resolve against once
        xWiki serves the page, so links break. Reversed by `_rewrite_links_in`
        on read, so every other layer still sees plain bundle-relative links.
        Leaves alone anything with a scheme ("://") — an external citation
        link that happens to end in .md, not one of ours.

        Only a link whose target the store actually holds is promoted (ADR
        0021). A link to a page the bundle does not hold keeps its **label as
        plain visible text**, with the target carried in HTML comments either
        side (ADR 0024): ADR 0021 left it a plain `.md` href on the theory that
        this was "inert, which is honest", but xWiki renders `](/services/x.md)`
        as a real <a href> resolving against the web root — clickable, 404, and
        indistinguishable from a working link until clicked, which is the
        outcome ADR 0021 set out to prevent. The sentence still reads normally,
        no <a> is emitted, and `read` reconstructs the link exactly, so OKF
        §5.3's forward-reference survives and `_dangling_note` keeps reporting
        it. `agent.refresh_stored_links` re-runs this pass after an Operation,
        so a target written later is promoted to a live link then — the
        ordering inside a run does not decide a link's fate."""
        def repl(m: re.Match) -> str:
            label, href, frag = m.group(1), m.group(2), m.group(3) or ""
            if "://" in href:
                return m.group(0)
            if href not in known:
                return _DELINK_FMT.format(href=f"/{href}{frag}", label=label)
            return f"[{label}]({self.page_url(href)}{frag})"
        return MD_LINK_RE.sub(repl, content)

    def _rewrite_links_in(self, content: str) -> str:
        """Inverse of `_rewrite_links_out`: unwrap a de-linked target back into
        a link, then map live view URLs back to bundle-relative hrefs."""
        content = _DELINKED_RE.sub(lambda m: f"[{m.group(2)}]({m.group(1)})", content)
        prefix = self.base_url + "/bin/view/" + quote(self.space, safe="") + "/"
        def repl(m: re.Match) -> str:
            href, _, frag = m.group(1).partition("#")
            if not href.startswith(prefix):
                return m.group(0)
            path = "/".join(unquote(part) for part in href[len(prefix):].split("/"))
            return f"](/{path}.md{'#' + frag if frag else ''})"
        return _ANY_LINK_RE.sub(repl, content)

    def walk(self) -> List[str]:
        """The page list, cached until a write creates a page.

        `walk()` is one REST round-trip listing the whole space, and `write()`
        needs it to decide which cross-links resolve — so re-fetching per write
        made `refresh_stored_links` (a read+write of every page after every
        Operation) cost O(pages) redundant listings on top of its O(pages)
        reads and writes. Invalidated by any write of a page not already in the
        list, which is the only thing that can change what a link resolves to.

        ponytail: process-local, so a page created in xWiki's own UI mid-session
        stays invisible until the next new-page write. Drop the cache if
        concurrent external editing ever becomes a real workflow.
        """
        if self._walk_cache is None:
            self._walk_cache = sorted(
                self._from_ref(sp, name)
                for sp, name in self.client.list_all([self.space]))
        return self._walk_cache

    def list(self, rel: str = "") -> list[str]:
        """One level, matching LocalStore: names, subdirs with a '/' suffix."""
        prefix = rel.replace("\\", "/").strip("/")
        prefix = prefix + "/" if prefix else ""
        is_dir: dict[str, bool] = {}
        for p in self.walk():
            if not p.startswith(prefix):
                continue
            head, sep, _ = p[len(prefix):].partition("/")
            is_dir[head] = bool(sep) or is_dir.get(head, False)
        # sort by bare name, then suffix dirs — LocalStore sorts before appending '/'
        return [h + "/" if is_dir[h] else h for h in sorted(is_dir)]


def make_store(wiki_backend: str, *, wiki_dir=None, xwiki=None):
    if wiki_backend == "local":
        return LocalStore(wiki_dir)
    if wiki_backend == "xwiki":
        from wikiagent.xwiki_client import make_page_client
        return XWikiStore(make_page_client(xwiki), xwiki["space"],
                          base_url=xwiki.get("base_url", ""))
    raise ValueError(f"unknown WIKI_BACKEND: {wiki_backend!r} (expected local|xwiki)")
