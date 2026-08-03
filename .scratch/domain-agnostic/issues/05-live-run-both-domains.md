# Task: live run — both domains, and does `request_verification` actually fire?

Labels: wayfinder:task, ready-for-human
Status: open
Blocked-by: issues/01, issues/02, issues/03, issues/04
Map: ../MAP.md

## Goal

Run both domains end to end against a real frontier model and write down what happened.
This ticket is what turns "domain-agnostic" from a code review claim into an observed fact,
and it is the only thing that can answer the map's open risk.

**HITL.** Real paid API calls, and — if run on the xWiki backend — a wipe of a live space.
Do not execute without the user's explicit go-ahead.

## What to run

**A. The policy domain.** Point `.env` at `domains/policy/`, ingest the three sources, verify.
Capture: what the pack had to override, whether the swap really was `.env`-only, and whether
the predicted findings from ticket 04 materialised. A prediction that missed is a more useful
result than one that hit — write down which and why.

**B. The Meridian demo, unchanged.** `docs/demo.md` and `docs/demo-legacy.md` must still hold
after the rename and the prompt move. Anything that regressed is a bug in ticket 01 or 02.

**C. The open risk: does `request_verification` get called?** ADR 0027 says this is
unmeasured and refuses to build a fallback on a guess. Measure it deliberately:

- ingest a source that clearly warrants checking, on both domains;
- ingest one that clearly does not, and confirm the model declines rather than requesting
  everything reflexively — a tool that always fires is the deterministic option with extra
  steps and a worse cost profile;
- **run it from the watcher thread, not just the Router**, and confirm the pending records
  are still there at the next prompt. That path is the reason ADR 0027 exists.
- try at least one weaker model. The guards this codebase carries were all written for weak
  models, and an optional judgment-call tool is where a weak model fails first.

**D. Cost.** Wall-clock and token cost of an ingest with `AUTO_VERIFY=on` versus off, on the
Meridian corpus. The map cannot decide whether the default should stay on without this number.

## Deliverable

- `docs/demo-policy.md` — a walkthrough with **real captured output**, not predicted.
- The `.env` diff that constitutes a domain swap, verbatim, in `README.md`.
- A verdict on `request_verification`, written into the map's "Decisions so far": fires
  reliably / fires but over-eagerly / does not fire. If it does not, open a follow-up ticket
  for the deterministic trigger ADR 0027 describes — do not fix it inside this ticket.
- The `AUTO_VERIFY` cost number, and a recommendation on the default.
