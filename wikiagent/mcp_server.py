"""MCP server for external hosts (Claude Desktop, Claude Code, …).

Exposes exactly the four Operations and never the file primitives
(ADR 0005) — every entry point runs the same configured LLM backend.
Run: `uv run mcp_server.py` (stdio).
"""

import json

from mcp.server.fastmcp import FastMCP

from wikiagent.config import build


def make_server() -> FastMCP:
    """Build the configured Operations and wrap them as MCP tools."""
    _, _, _, ops = build()
    mcp = FastMCP("llm-wiki-okf-demo")

    @mcp.tool()
    def ingest_source(source: str) -> str:
        """Integrate a raw source (a sources/ file path or a URL) into the wiki."""
        return ops.ingest(source)

    @mcp.tool()
    def query_wiki(question: str) -> str:
        """Answer a question from the wiki (read-only); also opens it in a browser."""
        return ops.query(question)

    @mcp.tool()
    def lint_wiki() -> str:
        """Self-heal structural wiki issues (orphans, missing links, bad frontmatter)."""
        return ops.lint()

    @mcp.tool()
    def verify_page(page: str) -> str:
        """Check one wiki page's claims against the evidence tree; returns the JSON
        finding record. Read-only — applying findings is a separate human-gated
        step in the REPL, so an MCP host gets the audit, never the write."""
        return json.dumps(ops.verify(page), indent=2)

    @mcp.tool()
    def verify_wiki() -> str:
        """Check every wiki page's claims against the evidence tree (read-only)."""
        return json.dumps(ops.verify_all(), indent=2)

    return mcp


def main():
    make_server().run()


if __name__ == "__main__":
    main()
