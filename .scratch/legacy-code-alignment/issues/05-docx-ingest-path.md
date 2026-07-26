# Task: .docx ingest path

Labels: wayfinder:task
Status: ready-for-agent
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
