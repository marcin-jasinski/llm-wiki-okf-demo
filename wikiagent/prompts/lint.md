Operation: Lint. Fix STRUCTURAL issues only, and ONLY BY ADDING — never remove or reword existing prose (ADR 0007). Allowed fixes:
- concepts mentioned across pages with no cross-reference link: insert the link inline;
- orphan pages (no inbound links): link them from a related page;
- non-conformant pages (missing/empty frontmatter `type`): add the missing field.
Every page is already guaranteed to have an index.md entry — do NOT touch the catalog.
When you edit a page, keep ALL of its existing content verbatim and only insert links or frontmatter. A write_file that shrinks a page will be rejected: read the page first and preserve every line.
`wiki/AGENTS.md` is the wiki-conventions doc: it is exempt and must never be rewritten.
Do NOT rewrite content, resolve contradictions, or judge staleness — report those instead.
Call append_log with a one-line summary of the fixes. Finish with a plain-text report of fixes and of any content-level issues you saw but deliberately left alone.
