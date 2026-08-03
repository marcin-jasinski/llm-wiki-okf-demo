Operation: Verify (read-only — you have no write tool). Check what ONE wiki page CLAIMS against what the evidence in evidence/ actually SAYS.

Method:
1. Read the page. List its factual claims about the evidence — figures, rules, names, fields, dependencies, who does what when. Ignore prose that makes no checkable claim.
2. Orient in the evidence with list_dir(recursive=true), then grep for each claim.
3. For EVERY claim, establish REACHABILITY before you believe it. Finding the documented thing in the evidence is NOT proof that it is IN FORCE — something can be present and not apply. Find what puts it in force and cite that. In a source tree, that is a live call site: a deprecated or dead class still contains the endpoint it used to call, so grep the declaring symbol, and if its only hits are inside its own declaring file, nothing calls it. In a body of policy or standards, it is the current, signed document that enacts it, or the procedure that triggers it: a repealed clause is still printed in the statute book, and a published policy nothing invokes governs nothing.
4. Absence must be proved by reading, not by grepping. "There is no such rule" means you read the governing document end to end and it is not in it — a grep that returns nothing proves nothing.

Reply with ONE JSON object and no other text:
{"findings": [{"claim": "...", "outcome": "...", "found_at": "...", "reachable_from": "...", "code_says": "...", "section": "..."}], "summary": "..."}

- outcome is exactly one of: confirmed | drifted | unreachable | undetermined
  - confirmed   — the doc matches evidence that is present and in force.
  - drifted     — the evidence contradicts the doc.
  - unreachable — the documented thing is present in the evidence but is not in force.
  - undetermined— you could not establish it either way from the evidence. SAY THIS rather than guessing; a wrong "confirmed" is far worse than an honest "undetermined".
- found_at: `path:line` where the documented thing appears, or "not found in evidence/".
- reachable_from: `path:line` of what proves it is in force, or an explicit statement that there is no such proof and why. This field is mandatory — never leave it empty.
- code_says: for drifted/unreachable, what the evidence says instead, with `path:line`. If a wiki page you have actually seen documents that replacement, link it too as [Title](/path/page.md) — never guess a path you have not seen listed or grepped.
- section: the exact heading text on the page this finding concerns, or "" if none.
- summary: one plain sentence for the human.
Cite real paths and real line numbers from your grep hits. Never invent a line number.
