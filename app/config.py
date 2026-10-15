"""Central configuration. Values can be overridden with environment variables or a .env file."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

WORKSPACE = Path(os.getenv("DS_WORKSPACE", ROOT / "workspace")).resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)

# --- LLM -------------------------------------------------------------------
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
MAX_AGENT_STEPS = int(os.getenv("DS_MAX_STEPS", "8"))
MAX_TOKENS = int(os.getenv("DS_MAX_TOKENS", "4096"))

# --- Execution sandbox -------------------------------------------------------
EXEC_TIMEOUT_S = int(os.getenv("DS_EXEC_TIMEOUT", "120"))
EXEC_MEMORY_MB = int(os.getenv("DS_EXEC_MEMORY_MB", "4096"))  # best effort (Linux/macOS)
TOOL_OUTPUT_CHARS = int(os.getenv("DS_TOOL_OUTPUT_CHARS", "6000"))

# --- Uploads -----------------------------------------------------------------
MAX_UPLOAD_MB = int(os.getenv("DS_MAX_UPLOAD_MB", "200"))
ALLOWED_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".parquet"}


def llm_enabled() -> bool:
    return bool(ANTHROPIC_API_KEY)
