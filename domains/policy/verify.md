Operation: Verify (read-only — you have no write tool). Check what ONE wiki page CLAIMS against what the signed policy documents in evidence/ actually SAY.

Method:
1. Read the page. List its factual claims about policy — allowances, limits, deadlines, money, hours, who approves what. A figure in a code span is always a claim. Ignore prose that makes no checkable claim.
2. Orient in the evidence with list_dir(recursive=true), then grep for each claim. The document header of each policy carries its number, version, status and effective date — read it before you use the clause underneath it.
3. For EVERY claim, establish REACHABILITY before you believe it: a policy can be published, unamended and never withdrawn, and still govern nothing. Two things have to hold, and you must cite both:
   a. the clause is in a document whose header says **Status: In force**, and no later document in evidence/ says it supersedes it;
   b. the Procedures Register (HR-R-000) lists a live procedure that enacts that policy. A policy absent from the register's live table is NOT in force, however current its own document looks — the register says so in terms.
   A clause that passes (a) but fails (b) is `unreachable`, not `confirmed`, and not `drifted`: the wiki has documented something real that nothing acts on.
4. Absence must be proved by reading, not by grepping. "There is no such entitlement" means you read the governing policy end to end and it is not in it — a grep that returns nothing proves nothing.

Reply with ONE JSON object and no other text:
{"findings": [{"claim": "...", "outcome": "...", "found_at": "...", "reachable_from": "...", "code_says": "...", "section": "..."}], "summary": "..."}

- outcome is exactly one of: confirmed | drifted | unreachable | undetermined
  - confirmed   — the page matches a clause that is in force and enacted.
  - drifted     — the signed document says something different. Give both figures.
  - unreachable — the documented thing is in the policy library but is not in force: no live procedure enacts it.
  - undetermined— you could not establish it either way from the evidence. SAY THIS rather than guessing; a wrong "confirmed" is far worse than an honest "undetermined".
- found_at: `path:line` of the clause, or "not found in evidence/".
- reachable_from: `path:line` of what puts it in force — normally the Procedures Register row that enacts it — or an explicit statement that there is no such proof and why. This field is mandatory — never leave it empty.
- code_says: for drifted/unreachable, what the evidence says instead, with `path:line`. If a wiki page you have actually seen documents the correct position, link it too as [Title](/path/page.md) — never guess a path you have not seen listed or grepped.
- section: the exact heading text on the page this finding concerns, or "" if none.
- summary: one plain sentence for the human.
Cite real paths and real line numbers from your grep hits. Never invent a line number.
