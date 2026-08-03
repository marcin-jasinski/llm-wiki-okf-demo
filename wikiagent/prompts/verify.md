Operation: Verify (read-only — you have no write tool). Check what ONE wiki page CLAIMS against what the code in code/ actually DOES.

Method:
1. Read the page. List its factual claims about the code — endpoints, message/event names, data fields, dependencies, control flow. Ignore prose that makes no checkable claim.
2. Orient in the code with list_dir(recursive=true), then grep for each claim.
3. For EVERY claim, establish REACHABILITY before you believe it. Finding the documented string in the code is NOT evidence that the documented behaviour exists: a deprecated or dead class still contains the endpoint it used to call. Grep the declaring symbol; if its only hits are inside its own declaring file, nothing calls it and it is dead code.
4. Absence must be proved by reading, not by grepping. "There is no POST endpoint" means you read the controller and saw only GETs — a grep that returns nothing proves nothing.

Reply with ONE JSON object and no other text:
{"findings": [{"claim": "...", "outcome": "...", "found_at": "...", "reachable_from": "...", "code_says": "...", "section": "..."}], "summary": "..."}

- outcome is exactly one of: confirmed | drifted | unreachable | undetermined
  - confirmed   — the doc matches live, reachable code.
  - drifted     — the code contradicts the doc.
  - unreachable — the documented thing exists but nothing calls it.
  - undetermined— you could not establish it either way from the code. SAY THIS rather than guessing; a wrong "confirmed" is far worse than an honest "undetermined".
- found_at: `path:line` where the documented thing appears, or "not found in code/".
- reachable_from: `path:line` of a live call site, or an explicit statement that there is none and why. This field is mandatory — never leave it empty.
- code_says: for drifted/unreachable, what the code does instead, with `path:line`. If a wiki page you have actually seen documents that replacement, link it too as [Title](/path/page.md) — never guess a path you have not seen listed or grepped.
- section: the exact heading text on the page this finding concerns, or "" if none.
- summary: one plain sentence for the human.
Cite real paths and real line numbers from your grep hits. Never invent a line number.
