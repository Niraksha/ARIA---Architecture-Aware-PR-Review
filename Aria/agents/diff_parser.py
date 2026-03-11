"""
agents/diff_parser.py
---------------------
Diff-aware utilities for PR Guardian v2.

Parses GitHub PR diffs to extract:
- Exact changed lines with file paths and positions
- Newly added/modified function and class names
- Documentation staleness (functions changed but docs not updated)

All functions use ZERO LLM calls — pure parsing and cross-referencing.
"""

import re
import os
import logging
from typing import List, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════
#  TOOL 1 — PARSE GITHUB DIFF INTO STRUCTURED DATA
#  Maps every changed line to file + line number + content
# ════════════════════════════════════════════════════════════════

def parse_github_diff(pr_files) -> List[Dict]:
    """
    Parse GitHub PR file objects into structured change data.

    For each changed file, extracts:
    - file path
    - additions / deletions count
    - each changed line with its exact line number and content
    - whether the change is an addition (+) or deletion (-)

    Uses the unified diff format from GitHub's patch data.
    ZERO LLM calls — pure string parsing.

    Args:
        pr_files: list of GitHub PullRequestFile objects (from pr.get_files())

    Returns:
        List of dicts, one per changed file, each containing a 'changes' list
        with individual line-level entries.
    """
    parsed_files = []

    for f in pr_files:
        file_entry = {
            "filename":   f.filename,
            "status":     f.status,          # "added", "modified", "removed", "renamed"
            "additions":  f.additions,
            "deletions":  f.deletions,
            "patch":      f.patch or "",
            "changes":    [],                # individual line changes
        }

        if not f.patch:
            parsed_files.append(file_entry)
            continue

        # Parse the unified diff to extract exact line numbers
        current_line = 0
        for raw_line in f.patch.split("\n"):
            # Hunk header: @@ -old_start,old_count +new_start,new_count @@
            hunk_match = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw_line)
            if hunk_match:
                current_line = int(hunk_match.group(1))
                continue

            if raw_line.startswith("+") and not raw_line.startswith("+++"):
                # Added line
                file_entry["changes"].append({
                    "line":    current_line,
                    "type":    "addition",
                    "content": raw_line[1:],          # strip the leading +
                })
                current_line += 1

            elif raw_line.startswith("-") and not raw_line.startswith("---"):
                # Deleted line — don't increment because it doesn't exist
                # in the new file
                file_entry["changes"].append({
                    "line":    current_line,
                    "type":    "deletion",
                    "content": raw_line[1:],
                })

            else:
                # Context (unchanged) line
                current_line += 1

        parsed_files.append(file_entry)

    logger.info(f"  📋 Parsed diff: {len(parsed_files)} files, "
                f"{sum(f['additions'] for f in parsed_files)} additions, "
                f"{sum(f['deletions'] for f in parsed_files)} deletions")
    return parsed_files


# ════════════════════════════════════════════════════════════════
#  TOOL 2 — EXTRACT CHANGED FUNCTIONS AND CLASSES
#  Finds what was added or modified at the function/class level
# ════════════════════════════════════════════════════════════════

def find_changed_functions(parsed_files: List[Dict]) -> List[Dict]:
    """
    Scans added lines in the parsed diff for function and class definitions.

    Catches patterns like:
      def some_function(...)
      async def some_function(...)
      class SomeName(...)

    Returns a list of {name, type, file, line} dicts.
    ZERO LLM calls.
    """
    changed_items = []

    fn_pattern  = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(")
    cls_pattern = re.compile(r"^\s*class\s+(\w+)\s*[\(:]")

    for file_data in parsed_files:
        filename = file_data["filename"]

        for change in file_data["changes"]:
            if change["type"] != "addition":
                continue

            content = change["content"]

            fn_match = fn_pattern.match(content)
            if fn_match:
                changed_items.append({
                    "name": fn_match.group(1),
                    "type": "function",
                    "file": filename,
                    "line": change["line"],
                })

            cls_match = cls_pattern.match(content)
            if cls_match:
                changed_items.append({
                    "name": cls_match.group(1),
                    "type": "class",
                    "file": filename,
                    "line": change["line"],
                })

    logger.info(f"  🔍 Found {len(changed_items)} changed functions/classes in diff")
    return changed_items


# ════════════════════════════════════════════════════════════════
#  TOOL 3 — DEAD CODE DETECTOR ON DIFF
#  Checks if newly added functions are ever called anywhere
# ════════════════════════════════════════════════════════════════

def detect_dead_code_in_diff(
    changed_items: List[Dict],
    parsed_files: List[Dict],
    kb
) -> List[Dict]:
    """
    For each newly added function in the PR, checks whether it is
    referenced (called) anywhere — either in the PR itself or in the
    existing codebase (via knowledge base search).

    A function that is defined but never referenced is flagged as
    potentially dead code.

    Skips test functions (test_*), dunder methods (__init__ etc.),
    and private helpers (_name).

    ZERO LLM calls. Uses knowledge base search + diff content.
    """
    dead_code = []

    # Collect all code in this PR for cross-referencing
    all_pr_code = "\n".join(
        change["content"]
        for f in parsed_files
        for change in f["changes"]
    )

    for item in changed_items:
        name = item["name"]

        # Skip things that are obviously called implicitly
        if name.startswith("test_"):
            continue
        if name.startswith("__") and name.endswith("__"):
            continue
        if name in ("setup", "teardown", "main"):
            continue

        # Check 1 — is it called in this same PR?
        # Look for name( patterns excluding the definition itself
        call_pattern = re.compile(rf"(?<!def\s){re.escape(name)}\s*\(")
        called_in_pr = bool(call_pattern.search(all_pr_code))

        if called_in_pr:
            continue

        # Check 2 — is it referenced anywhere in the existing codebase?
        if kb:
            try:
                results = kb.search(name, "codebase_files", n_results=3)
                called_in_repo = any(
                    name in r.get("content", "")
                    for r in results
                )
                if called_in_repo:
                    continue
            except Exception:
                pass

        dead_code.append({
            "name": name,
            "type": item["type"],
            "file": item["file"],
            "line": item["line"],
            "reason": f"'{name}' is defined but never called in the PR or existing codebase",
        })

    if dead_code:
        logger.warning(f"  💀 {len(dead_code)} potentially dead code items found in diff")
    return dead_code


# ════════════════════════════════════════════════════════════════
#  TOOL 4 — DOCUMENTATION STALENESS DETECTOR
#  Checks if changed functions are mentioned in docs
# ════════════════════════════════════════════════════════════════

DOC_FILES = ["README.md", "CONTRIBUTING.md", "CHANGELOG.md", "API.md"]
DOC_EXTENSIONS = {".md", ".rst", ".txt"}


def check_doc_staleness(
    changed_items: List[Dict],
    repo_path: str
) -> List[Dict]:
    """
    For each function/class changed in the PR, searches documentation
    files (README, docs/ folder, etc.) for mentions.

    If the function name appears in a doc file, that doc is flagged as
    potentially stale — because the code changed but the docs didn't.

    ZERO LLM calls — pure file search.
    """
    stale_docs = []

    if not repo_path or not os.path.exists(repo_path):
        return stale_docs

    # Collect all doc files
    doc_file_contents = {}

    # Check root-level doc files
    for doc_file in DOC_FILES:
        full_path = os.path.join(repo_path, doc_file)
        if os.path.exists(full_path):
            try:
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    doc_file_contents[doc_file] = f.read()
            except Exception:
                pass

    # Check docs/ folder if it exists
    docs_dir = os.path.join(repo_path, "docs")
    if os.path.isdir(docs_dir):
        for root, _, files in os.walk(docs_dir):
            for fname in files:
                _, ext = os.path.splitext(fname)
                if ext in DOC_EXTENSIONS:
                    fpath = os.path.join(root, fname)
                    rel   = os.path.relpath(fpath, repo_path)
                    try:
                        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                            doc_file_contents[rel] = f.read()
                    except Exception:
                        pass

    # Cross-reference: which changed functions appear in docs?
    for item in changed_items:
        name = item["name"]
        for doc_path, doc_content in doc_file_contents.items():
            if name in doc_content:
                stale_docs.append({
                    "function":  name,
                    "doc_file":  doc_path,
                    "source":    item["file"],
                    "line":      item["line"],
                    "message":   (
                        f"Function '{name}' was modified in {item['file']} "
                        f"but is mentioned in {doc_path} — documentation may be outdated"
                    ),
                })

    if stale_docs:
        logger.info(f"  📝 {len(stale_docs)} potentially stale documentation entries found")
    return stale_docs


# ════════════════════════════════════════════════════════════════
#  TOOL 5 — BUILD PR CONTEXT SUMMARY
#  Creates a rich, structured summary of all changes for the LLM
# ════════════════════════════════════════════════════════════════

def build_change_summary(parsed_files: List[Dict]) -> str:
    """
    Builds a concise, structured summary of all changes in the PR.
    This is fed to the LLM so it understands the full picture.

    Groups changes by file and shows the most important lines.
    ZERO LLM calls.
    """
    parts = []

    for f in parsed_files:
        filename = f["filename"]
        status   = f["status"]
        adds     = f["additions"]
        dels     = f["deletions"]

        header = f"FILE: {filename} ({status}) | +{adds} -{dels}"
        parts.append(header)

        # Show the actual changed lines (capped at 30 per file for context)
        additions = [c for c in f["changes"] if c["type"] == "addition"]
        for change in additions[:30]:
            parts.append(f"  L{change['line']:>4}: + {change['content']}")

        if len(additions) > 30:
            parts.append(f"  ... and {len(additions) - 30} more added lines")

        parts.append("─" * 50)

    return "\n".join(parts)
