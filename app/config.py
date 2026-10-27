"""Central configuration. Values can be overridden with environment variables or a .env file."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

WORKSPACE = Path(os.getenv("DS_WORKSPACE", ROOT / "workspace")).resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)

# --- Token budget ------------------------------------------------------------
# DS_BUDGET picks a preset; any individual DS_* variable below still overrides it.
#   saver    : cheapest. No chart images to the model, short history, simple requests are
#              answered by the built-in analysis (0 tokens), tight session cap.
#   balanced : default. Prompt caching, small chart images, trimmed history and prompts.
#   full     : the original behaviour: richest context, highest cost, no session cap.
_PRESETS = {
    "saver": dict(steps=5, max_tokens=2048, images=0, keep_turns=1, tool_chars=2500,
                  table_rows=6, head_rows=3, max_cols=30, offline_first=True, session_budget=150_000, kn_passages=3, kn_chars=2400),
    "balanced": dict(steps=8, max_tokens=4096, images=1, keep_turns=3, tool_chars=4000,
                     table_rows=8, head_rows=5, max_cols=45, offline_first=False, session_budget=500_000, kn_passages=4, kn_chars=3600),
    "full": dict(steps=8, max_tokens=6144, images=3, keep_turns=1000, tool_chars=6000,
                 table_rows=12, head_rows=1000, max_cols=60, offline_first=False, session_budget=0, kn_passages=5, kn_chars=5000),
}
BUDGET = os.getenv("DS_BUDGET", "balanced").strip().lower()
if BUDGET not in _PRESETS:
    BUDGET = "balanced"
_P = _PRESETS[BUDGET]


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


# --- LLM -------------------------------------------------------------------
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
MAX_AGENT_STEPS = _env_int("DS_MAX_STEPS", _P["steps"])          # tool-use rounds per question
MAX_TOKENS = _env_int("DS_MAX_TOKENS", _P["max_tokens"])         # output cap per model call
PROMPT_CACHING = os.getenv("DS_PROMPT_CACHING", "1") != "0"      # reuse the repeated prompt prefix
FIGURES_PER_RESULT = 0 if os.getenv("DS_SEND_FIGURES_TO_MODEL") == "0" else _env_int("DS_FIGURES_PER_RESULT", _P["images"])
FIGURE_MAX_PX = _env_int("DS_FIGURE_MAX_PX", 768)                # longest side of charts shown to the model
KEEP_TURNS = _env_int("DS_KEEP_TURNS", _P["keep_turns"])         # recent turns kept in full detail
TABLE_ROWS_TO_MODEL = _env_int("DS_TABLE_ROWS_TO_MODEL", _P["table_rows"])
PROFILE_HEAD_ROWS = _env_int("DS_PROFILE_HEAD_ROWS", _P["head_rows"])
PROFILE_MAX_COLS = _env_int("DS_PROFILE_MAX_COLS", _P["max_cols"])
OFFLINE_FIRST = os.getenv("DS_OFFLINE_FIRST", "1" if _P["offline_first"] else "0") == "1"
OFFLINE_FIRST_MAX_WORDS = _env_int("DS_OFFLINE_FIRST_MAX_WORDS", 12)
SESSION_TOKEN_BUDGET = _env_int("DS_SESSION_TOKEN_BUDGET", _P["session_budget"])  # 0 = unlimited

# --- Domain specialisation & authoritative knowledge --------------------------
# "marketing": answers are grounded first in IAB (iab.com) and ANA (ana.net) material.
# "general": the plain data-science assistant.
DOMAIN = os.getenv("DS_DOMAIN", "marketing").strip().lower()
KNOWLEDGE_DB = Path(os.getenv("DS_KNOWLEDGE_DB", WORKSPACE / "knowledge" / "index.sqlite"))
SOURCES_FILE = os.getenv("DS_SOURCES_FILE", "").strip()           # JSON file replacing the default sources
KNOWLEDGE_PASSAGES = _env_int("DS_KNOWLEDGE_PASSAGES", _P["kn_passages"])         # excerpts injected per question
KNOWLEDGE_MAX_CHARS = _env_int("DS_KNOWLEDGE_MAX_CHARS", _P["kn_chars"])  # about 900 tokens at the default
KNOWLEDGE_MAX_LOOKUPS = _env_int("DS_KNOWLEDGE_MAX_LOOKUPS", 2)   # extra consult_sources calls per question
KNOWLEDGE_TTL_DAYS = _env_int("DS_KNOWLEDGE_TTL_DAYS", 30)        # re-fetch pages older than this on sync
KNOWLEDGE_MAX_PAGES = _env_int("DS_KNOWLEDGE_MAX_PAGES", 150)     # pages per source per sync
KNOWLEDGE_AUTO_SYNC = os.getenv("DS_KNOWLEDGE_AUTO_SYNC", "1") != "0"  # quick sync at startup if empty

# --- Execution sandbox -------------------------------------------------------
EXEC_TIMEOUT_S = int(os.getenv("DS_EXEC_TIMEOUT", "120"))
EXEC_MEMORY_MB = int(os.getenv("DS_EXEC_MEMORY_MB", "4096"))  # best effort (Linux/macOS)
TOOL_OUTPUT_CHARS = _env_int("DS_TOOL_OUTPUT_CHARS", _P["tool_chars"])

# --- Uploads -----------------------------------------------------------------
MAX_UPLOAD_MB = int(os.getenv("DS_MAX_UPLOAD_MB", "200"))
ALLOWED_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".parquet"}


def llm_enabled() -> bool:
    return bool(ANTHROPIC_API_KEY)
