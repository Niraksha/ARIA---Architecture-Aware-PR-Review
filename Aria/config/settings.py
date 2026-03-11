"""
config/settings.py
------------------
All configuration and environment variables for ARIA.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── API Keys ──────────────────────────────────────────
GROQ_API_KEY          = os.getenv("GROQ_API_KEY")
GITHUB_TOKEN          = os.getenv("GITHUB_TOKEN")
GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")
SLACK_BOT_TOKEN       = os.getenv("SLACK_BOT_TOKEN")
SLACK_SIGNING_SECRET  = os.getenv("SLACK_SIGNING_SECRET")
SLACK_WEBHOOK_URL     = os.getenv("SLACK_WEBHOOK_URL")
BASE_URL              = os.getenv("BASE_URL", "") # Public ngrok URL

# ── Target Project Settings ───────────────────────────
REPO_PATH             = r"c:\2026 sem 6\aria\ComplexProject"
REPO_NAME             = "Niraksha/FinanceHub"

# ── Model Settings ────────────────────────────────────
LLM_MODEL             = "llama-3.3-70b-versatile"
LLM_TEMPERATURE       = 0.2
LLM_MAX_TOKENS        = 2000

# ── Knowledge Base Settings ───────────────────────────
KNOWLEDGE_BASE_DIR    = "./aria_knowledge_base"
CHUNK_SIZE            = 1000
CHUNK_OVERLAP         = 200

# ── File Types to Scan ────────────────────────────────
SUPPORTED_EXTENSIONS  = [
    ".py", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".go", ".rb", ".php",
    ".md", ".txt", ".yaml", ".yml", ".json"
]

# ── Files and Folders to Skip ─────────────────────────
SKIP_FOLDERS = [
    "node_modules", ".git", "__pycache__",
    "venv", ".venv", "dist", "build",
    ".next", "coverage", ".pytest_cache"
]

# ── Validation ────────────────────────────────────────
required = {
    "GROQ_API_KEY":         GROQ_API_KEY,
    "GITHUB_TOKEN":         GITHUB_TOKEN,
    "SLACK_BOT_TOKEN":      SLACK_BOT_TOKEN,
    "SLACK_SIGNING_SECRET": SLACK_SIGNING_SECRET,
}

missing = [k for k, v in required.items() if not v]
if missing:
    raise EnvironmentError(
        f"\n❌ Missing environment variables: {', '.join(missing)}\n"
        f"👉 Add them to your .env file\n"
    )
