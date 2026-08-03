"""Configuration and composition root: .env → settings → client/store/Operations.

One OpenAI-compatible client serves both LLM backends (ADR 0003); the Wiki
Store is selected by WIKI_BACKEND (ADR 0011).
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from wikiagent.agent import Operations
from wikiagent.primitives import Primitives
from wikiagent.store import make_store

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


@dataclass
class Settings:
    wiki_dir: Path
    raw_sources_dir: Path
    llm_backend: str
    model_name: str
    openrouter_api_key: str
    lmstudio_base_url: str
    lmstudio_model: str
    wiki_backend: str
    xwiki: dict
    # Optional: only Verify uses it (ADR 0018), so a wiki-only setup needs no
    # EVIDENCE_DIR.
    evidence_dir: Path | None = None
    # Whether Ingest may request verification of a page it just wrote (ADR
    # 0027). On by default; the tool is offered only when this is on AND an
    # evidence tree is configured, which are two different states.
    auto_verify: bool = True
    # Optional Domain Pack (ADR 0025): a directory of prompt overrides. Nothing
    # reads this field to resolve a prompt — agent.load_prompt reads $DOMAIN_DIR
    # itself, per call, which is what makes an edit land on the next turn rather
    # than the next run. It is here so which pack is active is visible in the
    # one place every other setting is.
    domain_dir: Path | None = None

    @property
    def model(self) -> str:
        """The model for the active backend (ADR 0003: model rides with the brain)."""
        if self.llm_backend == "lmstudio":
            return self.lmstudio_model or self.model_name
        return self.model_name


def load_settings() -> Settings:
    load_dotenv()
    missing = [k for k in ("WIKI_DIR", "RAW_SOURCES_DIR", "MODEL_NAME") if not os.getenv(k)]
    if missing:
        raise SystemExit(f"missing required .env settings: {', '.join(missing)} "
                         "(copy .env.example to .env and fill it in)")
    # CODE_DIR is still accepted as a synonym for EVIDENCE_DIR (ADR 0026): a
    # rename that silently disables Verify in an existing .env is a worse bug
    # than a redundant setting.
    evidence_dir = os.getenv("EVIDENCE_DIR") or os.getenv("CODE_DIR")
    wiki_backend = os.getenv("WIKI_BACKEND", "local")
    if wiki_backend == "xwiki":
        missing_x = [k for k in ("XWIKI_BASE_URL", "XWIKI_USER", "XWIKI_PASSWORD",
                                 "XWIKI_SPACE") if not os.getenv(k)]
        if missing_x:
            raise SystemExit(f"WIKI_BACKEND=xwiki needs: {', '.join(missing_x)}")
    return Settings(
        wiki_dir=Path(os.environ["WIKI_DIR"]),
        raw_sources_dir=Path(os.environ["RAW_SOURCES_DIR"]),
        # Optional: only the Verify Operation needs it, and it stays local disk
        # even when the wiki lives on xWiki (ADR 0018).
        evidence_dir=Path(evidence_dir) if evidence_dir else None,
        domain_dir=Path(os.environ["DOMAIN_DIR"]) if os.getenv("DOMAIN_DIR") else None,
        auto_verify=os.getenv("AUTO_VERIFY", "on").strip().lower()
        not in ("off", "0", "false", "no"),
        llm_backend=os.getenv("LLM_BACKEND", "openrouter"),
        model_name=os.environ["MODEL_NAME"],
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", ""),
        lmstudio_base_url=os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234/v1"),
        lmstudio_model=os.getenv("LMSTUDIO_MODEL", ""),
        wiki_backend=wiki_backend,
        xwiki={
            "base_url": os.getenv("XWIKI_BASE_URL", ""),
            "user": os.getenv("XWIKI_USER", ""),
            "password": os.getenv("XWIKI_PASSWORD", ""),
            "wiki": os.getenv("XWIKI_WIKI", "xwiki"),
            "space": os.getenv("XWIKI_SPACE", ""),
        },
    )


def make_client(s: Settings) -> OpenAI:
    if s.llm_backend == "openrouter":
        if not s.openrouter_api_key:
            raise SystemExit("LLM_BACKEND=openrouter but OPENROUTER_API_KEY is not set")
        return OpenAI(base_url=OPENROUTER_BASE_URL, api_key=s.openrouter_api_key)
    if s.llm_backend == "lmstudio":
        return OpenAI(base_url=s.lmstudio_base_url, api_key="lm-studio")
    raise SystemExit(f"unknown LLM_BACKEND: {s.llm_backend!r} (expected openrouter|lmstudio)")


def build():
    """Everything an entry point needs: (settings, client, primitives, operations)."""
    s = load_settings()
    client = make_client(s)
    store = make_store(s.wiki_backend, wiki_dir=s.wiki_dir, xwiki=s.xwiki)
    prims = Primitives(store, s.raw_sources_dir, s.evidence_dir)
    ops = Operations(prims, client, model=s.model, auto_verify=s.auto_verify)
    return s, client, prims, ops
