# Task: one-command demo setup

Labels: wayfinder:task
Status: closed (2026-07-27)
Blocked-by: — (frontier)
Map: ../MAP.md

## Question

Collapse the pre-demo setup into one command, so it cannot half-fail and leave you debugging
in front of an audience.

Today it is a sequence a presenter runs by hand, from
[`docs/demo-legacy.md`](../../../docs/demo-legacy.md) and the old map's ticket 08:

```
uv run scripts/reset_sources.py      # empties demo/sources/ and demo/wiki/
uv run scripts/reset_xwiki.py        # wipes the WikiDemo space over REST
cp demo/sources.legacy/*.docx demo/sources/
# … then wait for the watcher, or ingest each explicitly from the REPL
```

Pure operational insurance — no design decisions, which is why this is unblocked and can be
taken any time.

### Scope

- Wrap reset + baseline pre-ingest into one entry point. Extend the existing scripts rather
  than adding a fourth; `scripts/` already holds three and this is a wrapper, not a new
  concern.
- It must **report what it did and verify the end state** — page count, and that the
  catalog is non-empty. A setup script that exits 0 having silently ingested nothing is
  worse than no script.
- `reset_sources.py` deliberately does **not** touch `demo/code/`. Keep that. The re-verify
  beat edits a tracked Java file and needs `git` to undo it, not a reset script — and a
  setup script that wiped an uncommitted code edit mid-rehearsal would be its own disaster.
- Idempotent, and safe to run twice while nervous.

### Depends on a decision the map has not made

The map's fog: **what the pre-demo state should be** — the five baseline docs ingested but
*unverified* (so Verify runs live on them), or ingested *and* verified green (so only the
live doc's drift stands out). The script has to be able to produce whichever ticket 13
chooses.

Do not block on it. Build the reset + ingest path now and make verification a flag; ticket 13
picks the default. If that flag turns out to be the whole question, say so and hand it back.

### Note

Once the corpus is six documents (ticket 05), this script is also what ticket 11 uses to get
to a clean starting state before measuring. Written now, it pays for itself twice.
