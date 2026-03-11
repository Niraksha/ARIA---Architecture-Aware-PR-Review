"""
state/aria_state.py (ARIA v2)
------------------------------
Shared state — now includes security findings,
dependency map, risk level and agent reasoning.
"""

from typing import TypedDict, Optional, List, Dict, Any


class ARIAState(TypedDict):

    # ── Developer Info ────────────────────────────────
    developer_name:      str
    developer_slack_id:  str
    repo_path:           str
    repo_name:           str

    # ── Scanner Agent Output (v2) ─────────────────────
    scan_complete:       bool
    knowledge_base_path: str
    codebase_summary:    str
    modules_found:       List[Dict]
    total_files:         int
    key_files:           List[str]

    # ── NEW v2 Scanner Fields ─────────────────────────
    security_issues:     List[Dict]   # Real security findings from regex scanner
    dependency_map:      Dict         # File dependency graph from AST
    risk_level:          str          # LOW / MEDIUM / HIGH — agent decided
    reasoning:           Dict         # Full agent reasoning results
    codebase_visual_report: str       # Mermaid diagrams: module map + dependency graph

    # ── Onboarding Agent Output ───────────────────────
    onboarding_complete: bool
    onboarding_plan:     str
    week_topics:         List[str]

    # ── Q&A Agent ─────────────────────────────────────
    qa_active:           bool
    last_question:       str
    last_answer:         str

    # ── PR Guardian ───────────────────────────────────
    pr_active:           bool
    current_pr_number:   int
    pr_review_text:      str

    # ── PR Guardian v2 Enhancements ───────────────────
    pr_inline_comments:  List[Dict]   # structured inline review comments
    pr_security_diff:    List[Dict]   # security issues found in the PR diff
    pr_dead_code:        List[Dict]   # dead code detected in PR changes
    pr_doc_impact:       List[Dict]   # documentation files that may need updating
    blast_radius:        Dict         # pre-computed impact analysis
    blast_image:         str          # public URL to the blast radius diagram

    # ── Supervisor Control ────────────────────────────
    current_step:        str
    errors:              List[str]
    messages:            List[str]
