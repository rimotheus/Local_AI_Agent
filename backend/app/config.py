import os
from pathlib import Path

WORKSPACE = Path(os.getenv("AGENT_WORKSPACE", "./workspace")).resolve()
TOKEN = os.getenv("AGENT_TOKEN", "")
LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8080/v1")
ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}
MAX_STEPS = 8
MAX_READ_CHARS = 8_000      # roughly 2-3K tokens per read
MAX_DIFF_CHARS = 20_000
APPROVAL_TIMEOUT_S = 120
AUDIT_LOG = Path(os.getenv("AGENT_AUDIT_LOG", "./audit.jsonl")).resolve()
CONTEXT_WINDOW = 16384     # must match num_ctx in your Modelfile
AUTO_COMPACT_AT = 0.35      # share of the window used by memory alone
MODEL = os.getenv("LLM_MODEL", "qwen-agent")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-cpu")
