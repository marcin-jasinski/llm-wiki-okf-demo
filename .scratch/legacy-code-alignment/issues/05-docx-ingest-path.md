# Task: .docx ingest path

Labels: wayfinder:task
Status: closed (2026-07-26)
Blocked-by: —
Map: ../MAP.md

## Question

Make the agent able to ingest real `.docx` files from the Raw Sources Directory.

Work to do:

- Add `python-docx` as a dependency (`pyproject.toml` / `uv.lock`).
- Extend the read path so a `.docx` source yields plain text/markdown to the LLM. Decide
  where the seam goes — extension dispatch inside `read_file`, or a distinct primitive — and
  keep it invisible to the model where possible: the LLM asks for a source file and gets text.
- Fidelity: headings, lists, tables, and bold runs matter for architecture docs. Decide what
  survives conversion and what is dropped; a table of endpoints flattened into prose soup
  would sabotage ticket 04's drift design.
- The background watcher must pick `.docx` up (check its glob/extension filter).
- `.docx` is binary — confirm nothing in the sandbox, the log, or the xWiki store path
  assumes UTF-8 text sources.
- Tests: a small generated `.docx` fixture through the read path, per /tdd.

Independent of the scenario content — buildable now.

## Outcome

Built. `python-docx` added; `wikiagent/docx_reader.py` is the whole conversion
(≈70 lines), recorded as [ADR 0020](../../../docs/adr/0020-docx-sources.md).

**The seam is `read_file`**, by extension dispatch on the read-only local path —
not a new primitive. A `read_docx` tool would make format a decision the model
has to get right before it can read a file, and every Operation prompt would have
to explain when to use which. Nothing in the tool specs or prompts mentions Word.

**`grep` had to go through the same helper**, which was the one real trap: a
`.docx` is a zip, so `grep(root="sources")` hit `UnicodeDecodeError`, skipped the
file, and returned a whole-tree scan that silently omitted the very documents the
run was about. Both call sites now share `Primitives._read_local`, so they cannot
disagree about what a source says. `UNREADABLE` (in `docx_reader`) is what a scan
skips rather than dies on — including a `.docx` still being copied in, which the
3-second watcher poll will happily catch half-written.

**Fidelity**: headings, lists, bold runs, tables — converted by walking the body
element, because `python-docx` exposes `document.paragraphs` and `document.tables`
as two separate collections, so the obvious loop lifts every table out of the prose
that qualifies it. The endpoint table was the reason to care: flattened into prose
soup it would have destroyed ticket 04's claims 2 and 3.

**The watcher needed no change** — it globs every file, not an extension
allow-list. Test added to pin that, since it was assumed rather than checked.

10 tests in `tests/test_docx_reader.py`, fixture generated in-test (a Word binary
in git is a blob nobody can review).
