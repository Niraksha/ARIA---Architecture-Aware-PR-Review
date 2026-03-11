import os
import sys
import logging
from typing import List

# Add parent directory to path so we can import agents/memory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory.knowledge_base import KnowledgeBase
from agents.scanner_agent import ast_analyse_file, scan_security
from config.settings import KNOWLEDGE_BASE_DIR

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

REPO_PATH = r"c:\2026 sem 6\aria\ComplexProject"
SKIP = ["node_modules", ".git", "__pycache__", "venv", ".venv", ".idea"]
SUPPORTED = [".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".md", ".json", ".yaml", ".yml"]

def reindex():
    print("\n🚀 ARIA — Re-indexing Knowledge Base for FinanceHub...")
    print(f"📁 Source: {REPO_PATH}")
    print(f"🧠 Store:  {KNOWLEDGE_BASE_DIR}")
    
    kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)
    
    # ── 1. Clear existing knowledge? ────────────────
    # (Optional: In this version we just upsert/update)
    
    count = 0
    modules = {}

    for root, dirs, files in os.walk(REPO_PATH):
        dirs[:] = [d for d in dirs if not any(s in d for s in SKIP)]
        for f in files:
            fpath = os.path.join(root, f)
            _, ext = os.path.splitext(f)
            if ext not in SUPPORTED:
                continue
            
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as fh:
                    content = fh.read()
                
                if len(content.strip()) < 10:
                    continue
                
                rel = os.path.relpath(fpath, REPO_PATH)
                mod = rel.replace("\\", "/").split("/")[0] if "/" in rel.replace("\\", "/") else "root"
                
                # Analyze code
                if ext == ".py":
                    ast_data = ast_analyse_file(rel, content)
                else:
                    ast_data = {"description": f"{ext} file"}
                
                desc = ast_data.get("description", "Code file")
                
                # Store in Knowledge Base
                kb.store_file(rel, content, desc, mod)
                
                if mod not in modules:
                    modules[mod] = []
                modules[mod].append(rel)
                
                count += 1
                print(f"  ✅ Indexed: {rel}")
            except Exception as e:
                print(f"  ❌ Failed:  {rel} ({e})")

    # ── 2. Store Module summaries ───────────────────
    for m_name, m_files in modules.items():
        kb.store_module(
            module_name = m_name,
            description = f"Module containing {len(m_files)} files related to {m_name}.",
            files       = m_files,
            purpose     = f"Core logic for {m_name} component."
        )

    print(f"\n✨ Re-indexing complete! {count} files processed.")
    print("ARIA now has full context of the FinanceHub codebase.")

if __name__ == "__main__":
    reindex()
