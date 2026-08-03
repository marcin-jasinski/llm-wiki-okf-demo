# Task: Ingest can request verification

Labels: wayfinder:task, ready-for-agent
Status: closed
Blocked-by: issues/02 (needs `EVIDENCE_DIR` to gate on)
Map: ../MAP.md

## Goal

Give Ingest a `request_verification(page, reason)` tool; verify the requested pages after the
ingest loop returns; land the findings in the existing human-gated apply queue, which must now
survive across REPL turns. Design settled in
**[ADR 0027](../../../docs/adr/0027-ingest-requested-verification.md)**.

**This is the map's only new agent capability and its concentrated risk.** Build it, then
assume nothing about whether the model calls it — ticket 05 finds that out.

## Scope

**The tool.** A new `TOOL_SPECS` entry, offered to `ingest()` only when `AUTO_VERIFY` is on
*and* `EVIDENCE_DIR` is configured. Dispatched in `_ingest_dispatch` — the existing home for
Ingest's one non-`Primitives` tool — appending to a `self.pending_verifications` list and
returning a "queued, not yet run" string, exactly as `record_supersession` does. It runs
nothing inline: a Verify inside Ingest's loop would eat the ingest's iteration budget, which
is the failure ADR 0018's one-page-per-call rule exists to prevent.

**The drain.** After `_loop` returns, in the same deterministic tail that already calls
`ensure_index_entries` and `refresh_stored_links`, run `self.verify(page)` per requested page.
Order matters — decide deliberately whether verification runs before or after
`refresh_stored_links`, and say why in a comment.

**The handoff.** `Router.run_ingest` already merges `ops.pending_supersessions` into its own
queue; the verification records merge into `router.pending_records` the same way. This is the
existing shape; do not invent a second one.

**The queue lifetime.** Delete `self.pending_records = []` from `handle()` (`router.py:124`).
It becomes long-lived like `pending_supersessions`, and for the identical reason — the comment
at `router.py:79-85` already explains it. **Then make `maybe_prompt_apply` clear the queue on
a declined `n`**, mirroring `maybe_prompt_supersede` (`repl.py:113-117`); without that, a
declined apply re-asks forever.

**The setting.** `AUTO_VERIFY`, default on, in `Settings`, `load_settings` and `.env.example`.
Off and `EVIDENCE_DIR`-unset are different states and both must disable the tool.

## Constraints

- **The apply gate does not move and does not weaken.** No auto-apply, unattended or
  otherwise. A `drifted` verdict rewrites a `# Verification` section, flips `status` and
  repaints a catalog badge; a human presses `y` for that.
- `reason` is never read by code. It goes in the report and in the `append_log` line so an
  operator can see why the model thought a page was worth checking.
- **The watcher path is the point.** `report_ingest` (`repl.py:32`) must show the verification
  summaries in its printed report, and the pending records must still be there when the human
  next hits enter. A test that only exercises the Router path proves nothing about this.
- Verify's own cost is per page — a five-page ingest requesting three checks is four LLM
  Operations. Ticket 05 measures it.

## Deliverable

- The tool, the queue, the drain, the setting, the `handle()` and `maybe_prompt_apply`
  changes.
- Tests against fakes: tool queues without running; drain runs one Verify per request;
  records reach `router.pending_records`; queue survives a subsequent `handle()` turn;
  declining clears it; tool absent when `AUTO_VERIFY=off` and when `EVIDENCE_DIR` is unset.
- No live run here — that is ticket 05.
