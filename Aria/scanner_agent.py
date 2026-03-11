"""
agents/scanner_agent.py
-----------------------
Agent 1 — The Codebase Scanner

This agent reads every file in the repository,
understands what each file does, and builds the knowledge base.

This runs FIRST when a new developer joins.
Everything else depends on what this agent discovers.
"""

import os
import logging
from typing import Dict, List
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from memory.knowledge_base import KnowledgeBase
from config.settings import (
    GROQ_API_KEY, LLM_MODEL, LLM_TEMPERATURE,
    SUPPORTED_EXTENSIONS, SKIP_FOLDERS, KNOWLEDGE_BASE_DIR
)
from state.aria_state import ARIAState

logger = logging.getLogger(__name__)

# LLM for understanding code
llm = ChatGroq(
    api_key     = GROQ_API_KEY,
    model_name  = LLM_MODEL,
    temperature = LLM_TEMPERATURE,
    max_tokens  = 500
)


def _should_skip(path: str) -> bool:
    """Check if a file or folder should be skipped."""
    for skip in SKIP_FOLDERS:
        if skip in path:
            return True
    return False


def _get_file_description(file_path: str, content: str) -> str:
    """Ask the LLM to describe what a file does in simple terms."""
    try:
        preview = content[:1500]
        response = llm.invoke([
            SystemMessage(content="You are a code analyst. Describe what this file does in 2-3 sentences. Be specific about its purpose and key functions. Keep it simple."),
            HumanMessage(content=f"File: {file_path}\n\nContent:\n{preview}")
        ])
        return response.content.strip()
    except Exception as e:
        logger.error(f"Error describing {file_path}: {e}")
        return f"File at {file_path}"


def _detect_module(file_path: str) -> str:
    """Detect which module a file belongs to based on its path."""
    parts = file_path.replace("\\", "/").split("/")
    if len(parts) > 1:
        return parts[-2]
    return "root"


def _get_codebase_summary(modules: List[Dict], total_files: int, repo_name: str) -> str:
    """Generate a high level summary of the entire codebase."""
    try:
        module_list = "\n".join([f"- {m['name']}: {m['description']}" for m in modules[:10]])
        response = llm.invoke([
            SystemMessage(content="You are a senior developer. Write a clear, friendly overview of this codebase for a new developer joining the team. Cover what the project does, its main modules, and how things connect. Maximum 200 words."),
            HumanMessage(content=f"""
Repository: {repo_name}
Total files: {total_files}
Modules found:
{module_list}
""")
        ])
        return response.content.strip()
    except Exception as e:
        logger.error(f"Summary error: {e}")
        return f"Codebase with {total_files} files across {len(modules)} modules."


# ════════════════════════════════════════════════════════════════
#  MAIN SCANNER AGENT FUNCTION
#  This is a LangGraph node — receives state, returns updated state
# ════════════════════════════════════════════════════════════════

def scanner_agent(state: ARIAState) -> ARIAState:
    """
    LangGraph Node: Scanner Agent

    Reads every file in the repository.
    Builds the knowledge base.
    Returns updated state with scan results.
    """
    logger.info(f"🔍 Scanner Agent starting for repo: {state['repo_path']}")
    state["current_step"] = "scanning"
    state["messages"].append("Scanner Agent started — reading codebase...")

    kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)

    repo_path    = state["repo_path"]
    files_data   = []
    modules_data = {}
    total_files  = 0
    key_files    = []

    # ── Walk through every file in the repo ──────────
    for root, dirs, files in os.walk(repo_path):

        # Skip unwanted folders
        dirs[:] = [d for d in dirs if not _should_skip(d)]

        for file in files:
            file_path = os.path.join(root, file)
            _, ext    = os.path.splitext(file)

            # Only process supported file types
            if ext not in SUPPORTED_EXTENSIONS:
                continue

            if _should_skip(file_path):
                continue

            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()

                if len(content.strip()) < 10:
                    continue

                # Get relative path
                rel_path    = os.path.relpath(file_path, repo_path)
                module_name = _detect_module(rel_path)

                logger.info(f"  📄 Scanning: {rel_path}")

                # Get AI description of this file
                description = _get_file_description(rel_path, content)

                # Store in knowledge base
                kb.store_file(
                    file_path   = rel_path,
                    content     = content,
                    description = description,
                    module      = module_name
                )

                # Track modules
                if module_name not in modules_data:
                    modules_data[module_name] = {
                        "name":        module_name,
                        "files":       [],
                        "description": ""
                    }
                modules_data[module_name]["files"].append(rel_path)

                # Track key files (main files, routes, services)
                if any(k in file.lower() for k in ["main", "app", "route", "service", "model", "agent"]):
                    key_files.append(rel_path)

                total_files += 1
                files_data.append({
                    "path":        rel_path,
                    "module":      module_name,
                    "description": description
                })

            except Exception as e:
                logger.error(f"Error reading {file_path}: {e}")
                continue

    # ── Build module summaries ────────────────────────
    modules_list = []
    for module_name, module_data in modules_data.items():
        # Combine file descriptions for this module
        file_descs = [f["description"] for f in files_data if f["module"] == module_name]
        module_desc = f"Contains {len(module_data['files'])} files. " + " ".join(file_descs[:2])

        kb.store_module(
            module_name = module_name,
            description = module_desc,
            files       = module_data["files"],
            purpose     = module_desc
        )

        modules_list.append({
            "name":        module_name,
            "description": module_desc,
            "files":       module_data["files"]
        })

    # ── Generate overall codebase summary ────────────
    codebase_summary = _get_codebase_summary(
        modules    = modules_list,
        total_files= total_files,
        repo_name  = state["repo_name"]
    )

    stats = kb.get_stats()
    logger.info(f"✅ Scanner complete — {total_files} files, {len(modules_list)} modules")
    logger.info(f"   Knowledge base: {stats}")

    # ── Update and return state ───────────────────────
    state["scan_complete"]       = True
    state["knowledge_base_path"] = KNOWLEDGE_BASE_DIR
    state["codebase_summary"]    = codebase_summary
    state["modules_found"]       = modules_list
    state["total_files"]         = total_files
    state["key_files"]           = key_files[:10]
    state["current_step"]        = "scan_complete"
    state["messages"].append(f"Scanner complete — {total_files} files scanned, {len(modules_list)} modules found.")

    return state
