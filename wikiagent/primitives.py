"""The six sandboxed file primitives — the LLM's uniform tool surface (ADR 0011).

Virtual paths route to three trees: "wiki/..." goes through the Wiki Store
(pluggable), "sources/..." reads the local Raw Sources Directory, and
"code/..." reads the local Code Root that Verify checks the wiki against
(ADR 0018). Writes are only ever allowed under wiki/ — the sandbox rule from
the README, enforced here rather than by convention, which is what makes both
sources/ and code/ read-only.
"""

import re
from datetime import datetime
from pathlib import Path

import httpx

from wikiagent.docx_reader import UNREADABLE, docx_to_markdown
from wikiagent.okf import LINK_RE, clean_frontmatter


class SandboxError(Exception):
    pass

ROOTS = ("wiki", "sources", "code")
READ_ONLY_ROOTS = ("sources", "code")

# grep returns every matching line, so one lazy pattern against a real source
# tree can dump the whole thing into the context window. Cap it, and always say
# so — silent truncation would let the model reason from a partial view it
# believes is complete (the failure ADR 0018 exists to prevent, in miniature).
GREP_MAX_HITS = 200

# A cross-link written with the TOOL path form instead of the bundle-relative one
# (`](/wiki/services/x.md)` for `](/services/x.md)`). The distinction is spelled
# out in OKF_CONVENTIONS and models still mix it up — and every consumer compares
# hrefs against `store.walk()`, which yields `services/x.md`, so the mismatch is
# silent and total: XWikiStore de-links the target (it looks unknown), the reader
# gets plain text instead of a link, `_dangling_note` reports a page that exists
# as missing, and `ensure_index_entries` re-appends an already-catalogued page
# under "Uncatalogued". Normalized at the single choke point every wiki write
# goes through, next to the tool-path fixup below, for the same reason.
_TOOL_PATH_LINK_RE = re.compile(r"\]\(/?wiki/")


def _split(path: str) -> tuple[str, str]:
    """Validate a virtual path and split into (root, relpath)."""
    path = path.replace("\\", "/").strip("/")
    parts = path.split("/")
    root, rel_parts = parts[0], parts[1:]
    if root not in ROOTS:
        raise SandboxError(
            f"path must start with {', '.join(r + '/' for r in ROOTS)}: {path}")
    if any(p in ("..", "") for p in rel_parts) or ":" in path:
        raise SandboxError(f"illegal path: {path}")
    return root, "/".join(rel_parts)


class Primitives:
    def __init__(self, store, sources_dir: Path, code_dir: Path | None = None):
        self.store = store
        self.sources_dir = Path(sources_dir).resolve()
        self.code_dir = Path(code_dir).resolve() if code_dir else None
        # Per-Operation write accumulator (ticket 14): every successful write_file
        # appends its rel path here, so append_log's "wrote: ..." line is sourced
        # from what actually happened, never from the model's own narration.
        self._writes: list[str] = []

    def reset_writes(self) -> None:
        """Clear the write accumulator. Called at the start of a deterministic
        flow that writes through `write_file` (Ingest, Lint, the Verify-apply
        and answer-filing steps in router.py) so a write left over from an
        unrelated earlier flow is never credited to this one's log entry."""
        self._writes = []

    def _local_dir(self, root: str) -> Path:
        """The on-disk directory behind a read-only root."""
        if root == "code":
            if self.code_dir is None:
                raise SandboxError(
                    "code/ is not configured — set CODE_DIR in .env to the source "
                    "checkout Verify should read")
            return self.code_dir
        return self.sources_dir

    @staticmethod
    def _read_local(path: Path) -> str:
        """Read a file under a read-only root as text, converting the formats
        the agent can't read raw (ADR 0020). One helper, so read_file and grep
        can never disagree about what a source file says."""
        if path.suffix.lower() == ".docx":
            return docx_to_markdown(path)
        return path.read_text(encoding="utf-8")

    def read_file(self, path: str) -> str:
        root, rel = _split(path)
        if root == "wiki":
            return self.store.read(rel)
        return self._read_local(self._local_dir(root) / rel)

    def write_file(self, path: str, content: str) -> str:
        # Assume wiki/ when the path carries no writable root. The system prompt
        # teaches bundle-relative paths ("services/x.md") for every other purpose,
        # so models routinely pass one here — and `sources/` is BOTH an OKF
        # subdirectory kind and a read-only root, so the rejection read as "source
        # summaries aren't writable" rather than "you forgot a prefix". Observed
        # live: three consecutive Ingests wrote nothing while narrating 13 created
        # pages, ignoring the error text each time. Writes are only ever legal
        # under wiki/, so a missing or read-only root is unambiguous, and the
        # read-only trees stay untouched either way (this redirects INTO the wiki,
        # it does not write to sources/ or code/).
        norm = path.replace("\\", "/").strip("/")
        if norm.split("/")[0] != "wiki":
            path = "wiki/" + norm
        _, rel = _split(path)
        if not rel:
            raise SandboxError("write_file needs a path inside wiki/")
        if rel == "AGENTS.md":
            raise SandboxError("wiki/AGENTS.md is read-only (wiki-conventions doc)")
        if rel == "log.md":
            raise SandboxError("wiki/log.md is append-only — use the append_log tool")
        if rel == "index.md":
            self._check_index_keeps_links(content)
        content = _TOOL_PATH_LINK_RE.sub("](/", content)
        self.store.write(rel, clean_frontmatter(content))
        self._writes.append(rel)
        return f"wrote {path}"

    def _check_index_keeps_links(self, new_content: str) -> None:
        """index.md is the catalog (OKF): every page it already links to must
        still be linked after a write. Entries may be reworded/reorganized
        freely — only silently dropping an existing catalog entry is rejected,
        which is what an ingest that forgets to merge in the prior index looks
        like (each run overwriting index.md with only its own new entry).

        Dropping a link to a page that does not exist is allowed (ADR 0021):
        that is a repair, and nothing else in the system can perform it — the
        rewriter keeps publishing a dangling entry as a live URL and
        `ensure_index_entries` only appends, so without this the dead entry is
        permanent. The guard's intent is untouched: a clobbering write drops
        links to pages that DO exist, and is still rejected."""
        try:
            old_content = self.store.read("index.md")
        except (FileNotFoundError, OSError):
            return
        dropped = set(LINK_RE.findall(old_content)) - set(LINK_RE.findall(new_content))
        dropped &= set(self.store.walk())
        if dropped:
            raise SandboxError(
                "wiki/index.md must keep every existing catalog entry: this write "
                f"drops the link(s) to {sorted(dropped)}. Read the current index.md "
                "and add to its entries instead of replacing them.")

    def append_log(self, message: str) -> str:
        """Append one timestamped entry to wiki/log.md at the bottom (OKF spec
        §7: append-only). Formatting and placement are deterministic — the LLM
        only supplies the message text. Entries are blank-line-separated, not
        just newline-separated: Markdown (incl. xWiki's CommonMark renderer)
        treats a single '\\n' as a soft break that collapses into the same
        line — a blank line forces each entry onto its own rendered line.

        Hybrid entry (ticket 14): the model's prose sentence is kept for
        readability, but the entry also carries a mechanical `wrote: ...` line
        listing every path `write_file` actually wrote since the accumulator was
        last reset or consumed — never the model's own claim of what it wrote.
        Consumed (cleared) here, so the next entry only reports its own writes.
        """
        entry = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] - {message}"
        if self._writes:
            entry += f"\nwrote: {', '.join(self._writes)}"
            self._writes = []
        try:
            old = self.store.read("log.md").rstrip("\n")
        except (FileNotFoundError, OSError):
            old = ""
        new_content = f"{old}\n\n{entry}\n" if old else f"{entry}\n"
        self.store.write("log.md", new_content)
        return f"appended to wiki/log.md: {entry}"

    def list_dir(self, path: str, recursive: bool = False) -> list[str]:
        """List a directory. `recursive` returns the whole subtree in one call —
        without it, a deep tree costs one call per directory level, and a Java
        source tree can exhaust the agent's whole iteration budget on directory
        walking alone before it reads a single file (measured: 41 calls against
        a 40-iteration ceiling).
        """
        root, rel = _split(path)
        if root == "wiki":
            if not recursive:
                return self.store.list(rel)
            prefix = f"{rel}/" if rel else ""
            return sorted(p for p in self.store.walk() if p.startswith(prefix))
        base = self._local_dir(root) / rel
        if recursive:
            return sorted(p.relative_to(base).as_posix() + ("/" if p.is_dir() else "")
                          for p in base.rglob("*"))
        return sorted(c.name + "/" if c.is_dir() else c.name for c in base.iterdir())

    def grep(self, pattern: str, root: str = "wiki") -> list[str]:
        """Regex search; returns "root/path:lineno:line" hits."""
        rx = re.compile(pattern)
        if root == "wiki":
            files = [(f"wiki/{p}", lambda p=p: self.store.read(p)) for p in self.store.walk()]
        elif root in READ_ONLY_ROOTS:
            base = self._local_dir(root)
            files = [
                (f"{root}/{p.relative_to(base).as_posix()}",
                 lambda p=p: self._read_local(p))
                for p in sorted(base.rglob("*")) if p.is_file()
            ]
        else:
            raise SandboxError(f"grep root must be one of {ROOTS}: {root}")
        hits = []
        for name, load in files:
            try:
                text = load()
            except UNREADABLE:
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{name}:{i}:{line}")
        if len(hits) > GREP_MAX_HITS:
            # ponytail: scans everything then truncates, rather than stopping early —
            # the extra work is a local regex pass and the honest count is worth it.
            # Stop early if a tree ever gets big enough for the scan itself to hurt.
            return hits[:GREP_MAX_HITS] + [
                f"... {len(hits) - GREP_MAX_HITS} more hits not shown — narrow your "
                "pattern; this list is TRUNCATED and not a complete view"]
        return hits

    def fetch_url(self, url: str) -> str:
        resp = httpx.get(url, follow_redirects=True, timeout=30)
        resp.raise_for_status()
        return resp.text
