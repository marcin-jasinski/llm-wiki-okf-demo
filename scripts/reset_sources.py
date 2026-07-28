"""Clear demo/sources/ and demo/wiki/ back to empty (docs/demo.md).

Both are gitignored working state: demo/sources/ is what the watcher/Ingest
consumes, demo/wiki/ is what Ingest generates (local backend only — for xWiki
use scripts/reset_xwiki.py instead). Run before a demo to discard whatever a
prior run left behind. Seeding demo/sources/ is a separate, explicit step done
when starting the demo, from whichever tracked pack that demo uses:
demo/sources.baseline/ (the Meridian demo's 5 markdown documents, docs/demo.md)
or demo/sources.legacy/ (the 2019 .docx pack, docs/demo-legacy.md). Both are
cleared the same way, so neither scenario needs its own reset script.

Not touched: demo/code/, the synthetic service tree Verify reads. It is tracked
source, and the legacy demo's re-verify beat deliberately edits it — undo that
with git, not with this script.

Both directories are cleared in place (contents removed, directory itself
kept) rather than deleted and recreated — the background watcher holds a
handle on demo/sources/, and deleting it out from under a running watcher
breaks the watch.

Run:  uv run scripts/reset_sources.py
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).parent.parent
SOURCES = ROOT / "demo" / "sources"
WIKI = ROOT / "demo" / "wiki"


def _clear(dir_path: Path, keep: frozenset[str] = frozenset()) -> None:
    """Empty dir_path in place, creating it if missing. Names in `keep` survive."""
    dir_path.mkdir(parents=True, exist_ok=True)
    for child in dir_path.iterdir():
        if child.name in keep:
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()


def main() -> None:
    _clear(SOURCES)
    print("cleared demo/sources/")

    # AGENTS.md is the one file in the wiki that Ingest did not generate: the
    # human-owned Wiki Conventions doc (CONTEXT.md), tracked in git and read
    # into every Operation's system prompt. Reset means "back to baseline", and
    # it is baseline — deleting it would silently drop the page-kind taxonomy
    # and the next ingest would invent its own categories again.
    _clear(WIKI, keep=frozenset({"AGENTS.md"}))
    print("cleared demo/wiki/ (kept AGENTS.md)")


if __name__ == "__main__":
    main()
