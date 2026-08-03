"""One-command pre-demo setup for the legacy-migration demo (ticket 09).

Collapses today's by-hand sequence (docs/demo-legacy.md, "Resetting for a
fresh run" + "Part 1") into one command:

    uv run scripts/reset_sources.py
    uv run scripts/reset_xwiki.py        # xWiki backend only
    cp demo/sources.legacy/*.docx demo/sources/
    # ... then ingest each, by hand or via the watcher

It reports what it did and verifies the end state (page count, non-empty
catalog) — a setup that exits 0 having silently ingested nothing is worse than
no script. Idempotent: it always resets first, so running it twice redoes the
same work rather than compounding it.

Never touches demo/code/ (reset_sources.py's rule: the re-verify beat edits a
tracked file there and is undone with git, not a reset script) or
demo/sources.legacy.extra/'s 2024 correction doc — ticket 13's live run
ingests that one on stage, not this script.

--verify additionally runs Verify against each freshly-ingested page and
applies the findings, so the baseline starts green (only the live doc's drift
stands out) instead of unverified (bare catalog, Verify runs live on
everything). Which of those the demo actually wants is the map's open staging
question — ticket 13 decides; this flag exists so setup can produce either
without waiting on that decision. Off by default: verifying is real LLM cost
that a rehearsal run of this script shouldn't pay for unless asked.

Run:  uv run scripts/setup_legacy_demo.py [--verify]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
# The repo root, for `wikiagent` below. `uv run scripts/setup_legacy_demo.py`
# puts the SCRIPT's directory on sys.path, not the working directory, so
# without this the documented command dies on ModuleNotFoundError. pytest hides
# the gap — its pythonpath = ["."] does the same job for the test suite only.
sys.path.insert(0, str(Path(__file__).parent.parent))
import reset_sources  # noqa: E402  (sibling script — see sys.path above)
import reset_xwiki  # noqa: E402

from wikiagent import okf  # noqa: E402
from wikiagent.agent import refresh_index_badges  # noqa: E402
from wikiagent.config import build  # noqa: E402
from wikiagent.router import summarize  # noqa: E402

BASELINE_DIR = Path(__file__).parent.parent / "demo" / "sources.legacy"


def _baseline_docs() -> list[str]:
    return sorted(p.name for p in BASELINE_DIR.glob("*.docx"))


def _check_conventions(prims) -> None:
    """Fail fast if the Wiki Conventions doc is not in place before the ingests.

    Installing it is the reset scripts' job (reset_sources keeps it on disk,
    reset_xwiki re-uploads it to the space), so this only verifies — the same
    check the manual flow gets for free by running those two scripts. Without
    it every Ingest runs with no page-kind taxonomy and invents its own
    categories, which is not obvious until the wiki is already built.
    """
    try:
        text = prims.read_file("wiki/AGENTS.md")
    except (FileNotFoundError, OSError):
        sys.exit("wiki/AGENTS.md is missing — the reset scripts install it; "
                 "check demo/wiki/AGENTS.md exists")
    print(f"[setup] conventions in place ({len(text)} bytes)")


def _ingest_baseline(ops, sources_dir: Path) -> None:
    for name in _baseline_docs():
        dest = sources_dir / name
        dest.write_bytes((BASELINE_DIR / name).read_bytes())
        report = ops.ingest(f"sources/{name}")
        first_line = report.splitlines()[0] if report else "(no report)"
        print(f"[ingest] {name}: {first_line}")


def _verify_baseline(ops, prims) -> None:
    pages = okf.concept_pages(prims.store)
    for page in pages:
        record = ops.verify(page)
        print(f"[verify] {summarize(record)}")
        if record.get("error") or not record.get("findings"):
            continue
        text = prims.store.read(record["page"])
        applied = okf.apply_findings(text, record["findings"], commit=record["commit"],
                                     evidence_dir=prims.evidence_dir)
        prims.write_file(f"wiki/{record['page']}", applied)
        refresh_index_badges(prims, [record["page"]])


def main() -> None:
    verify = "--verify" in sys.argv[1:]

    reset_sources.main()
    settings, _client, prims, ops = build()
    if settings.wiki_backend == "xwiki":
        reset_xwiki.main()

    _check_conventions(prims)
    _ingest_baseline(ops, settings.raw_sources_dir)
    if verify:
        _verify_baseline(ops, prims)

    pages = okf.concept_pages(prims.store)
    try:
        index = prims.store.read("index.md")
    except (FileNotFoundError, OSError):
        index = ""
    print(f"\n[setup] {len(pages)} concept page(s), "
         f"index.md {'non-empty' if index.strip() else 'EMPTY'}")
    if not pages or not index.strip():
        sys.exit("setup produced an empty wiki — check the ingest reports above")


if __name__ == "__main__":
    main()
