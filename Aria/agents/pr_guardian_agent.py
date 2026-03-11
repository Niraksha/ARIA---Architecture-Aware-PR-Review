"""
agents/pr_guardian_agent.py (ARIA v2)
--------------------------------------
Agent 4 — The PR Guardian (UPGRADED)

OLD way:  Fetch diff → 1 LLM call → post 1 big comment → done
NEW way:  Parse diff precisely → scan security on diff → detect dead code
          → check doc staleness → fetch codebase context → build rich context
          → 1 LLM call with structured JSON output
          → post INLINE review comments on exact lines
          → post GitHub Suggested Changes for simple fixes
          → send rich Slack notification with severity breakdown

What makes this a REAL agent:
- 6 analysis tools run BEFORE the LLM (zero LLM calls)
- LLM called ONCE with all findings pre-computed
- LLM outputs structured JSON (not free text)
- Agent posts inline comments on exact lines (not a wall of text)
- Agent generates one-click fix suggestions for trivial issues
"""

import json
import logging
import re
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from github import Github, GithubException
from slack_sdk.webhook import WebhookClient
from memory.knowledge_base import KnowledgeBase
from agents.scanner_agent import (
    scan_security,
    calculate_blast_radius,
    map_dependencies,
    scan_codebase_locally
)
from agents.diff_parser import (
    parse_github_diff,
    find_changed_functions,
    detect_dead_code_in_diff,
    check_doc_staleness,
    build_change_summary,
)
from agents.visualizer import (
    generate_blast_radius_diagram,
    generate_project_flowchart,
    generate_risk_heatmap
)
from config.settings import (
    GROQ_API_KEY, LLM_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS,
    GITHUB_TOKEN, SLACK_WEBHOOK_URL, KNOWLEDGE_BASE_DIR,
    BASE_URL  # We'll add this to settings.py
)
from state.aria_state import ARIAState

logger = logging.getLogger(__name__)

llm = ChatGroq(
    api_key     = GROQ_API_KEY,
    model_name  = LLM_MODEL,
    temperature = LLM_TEMPERATURE,
    max_tokens  = LLM_MAX_TOKENS
)

RISK_EMOJI = {
    "LOW": "✅", "MEDIUM": "⚠️",
    "HIGH": "🔴", "CRITICAL": "🚨", "UNKNOWN": "❓"
}


# ════════════════════════════════════════════════════════════════
#  STEP 1 — FETCH PR DATA + PARSE DIFF
# ════════════════════════════════════════════════════════════════

def _get_pr_data(repo_full_name: str, pr_number: int) -> dict:
    """
    Fetch PR details from GitHub and parse the diff into
    structured, line-aware data.
    """
    gh   = Github(GITHUB_TOKEN)
    repo = gh.get_repo(repo_full_name)
    pr   = repo.get_pull(pr_number)

    # Get raw file objects for diff parsing
    pr_files    = list(pr.get_files())
    parsed_diff = parse_github_diff(pr_files)

    return {
        "title":          pr.title,
        "author":         pr.user.login,
        "description":    pr.body or "No description provided.",
        "source_branch":  pr.head.ref,
        "target_branch":  pr.base.ref,
        "pr_url":         pr.html_url,
        "head_sha":       pr.head.sha,
        "files_changed":  pr.changed_files,
        "lines_added":    pr.additions,
        "lines_removed":  pr.deletions,
        "parsed_diff":    parsed_diff,
        "pr_files":       pr_files,
        "file_list":      [f.filename for f in pr_files],
    }


# ════════════════════════════════════════════════════════════════
#  STEP 2 — RUN ALL ANALYSIS TOOLS (ZERO LLM CALLS)
# ════════════════════════════════════════════════════════════════

def _run_pr_analysis(pr_data: dict, repo_path: str) -> dict:
    """
    Runs all code-analysis tools on the PR diff.
    Every tool is deterministic — ZERO LLM calls.

    Tools:
    1. Security scanner on diff content
    2. Changed function/class detector
    3. Dead code detector on new functions
    4. Documentation staleness checker
    5. Codebase context from knowledge base
    6. Change summary builder
    """
    parsed_diff = pr_data["parsed_diff"]
    kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)

    # ── Tool 1: Security scan on diff ─────────────────
    logger.info("  🔒 Running security scan on PR diff...")
    security_findings = []
    for file_data in parsed_diff:
        # Build content from additions only (new code being introduced)
        new_code = "\n".join(
            c["content"] for c in file_data["changes"]
            if c["type"] == "addition"
        )
        if new_code.strip():
            findings = scan_security(file_data["filename"], new_code)
            # Remap line numbers to the actual PR line positions
            for finding in findings:
                additions = [c for c in file_data["changes"] if c["type"] == "addition"]
                if finding["line"] <= len(additions):
                    finding["line"] = additions[finding["line"] - 1]["line"]
            security_findings.extend(findings)

    # ── Tool 2: Changed functions/classes ─────────────
    logger.info("  🔍 Detecting changed functions and classes...")
    changed_items = find_changed_functions(parsed_diff)

    # ── Tool 3: Dead code detection ───────────────────
    logger.info("  💀 Checking for dead code in diff...")
    dead_code = detect_dead_code_in_diff(changed_items, parsed_diff, kb)

    # ── Tool 4: Documentation staleness ───────────────
    logger.info("  📝 Checking documentation staleness...")
    doc_impact = check_doc_staleness(changed_items, repo_path)

    # ── Tool 5: Architectural Blast Radius ───────────
    logger.info("  💥 Calculating architectural blast radius...")
    blast_radius = {}
    blast_image  = ""
    if repo_path:
        local_files = scan_codebase_locally(repo_path)
        dep_map = map_dependencies(local_files)
        blast_radius = calculate_blast_radius(pr_data["file_list"], dep_map)
        
        # Blast radius data ready for Visualiser Agent
        logger.info("  📊 Impact analysis ready for Visualiser Agent")

    # ── Tool 6: Test Coverage ────────────────────────
    logger.info("  🧪 Checking test coverage for PR files...")
    coverage_score = 0
    if repo_path:
        from agents.scanner_agent import check_test_coverage
        # We need a list of file objects with 'rel_path' and 'functions'
        # Simulating that from pr_data and changed_items
        mock_files_data = []
        for f in pr_data["file_list"]:
            mock_files_data.append({
                "path": f,
                "ast_data": {"functions": [i["name"] for i in changed_items if i["file"] == f]}
            })
        coverage = check_test_coverage(repo_path, mock_files_data)
        coverage_score = coverage.get("coverage_percent", 0)

    # ── Tool 7: Codebase context from KB ──────────────
    logger.info("  🧠 Fetching codebase context from knowledge base...")
    change_summary = build_change_summary(parsed_diff)
    file_results   = kb.search(change_summary[:500], "codebase_files", n_results=5)
    history_results = kb.search(change_summary[:500], "pr_history", n_results=3)

    codebase_context_parts = []
    if file_results:
        codebase_context_parts.append("RELATED CODEBASE FILES:")
        for r in file_results:
            meta = r.get("metadata", {})
            codebase_context_parts.append(
                f"  - {meta.get('file_path', '')}: {meta.get('description', '')}"
            )
    if history_results:
        codebase_context_parts.append("\nRELATED PAST PRs:")
        for r in history_results:
            meta = r.get("metadata", {})
            codebase_context_parts.append(
                f"  - PR #{meta.get('pr_number', '?')}: {meta.get('title', '')} "
                f"| Risk: {meta.get('risk', 'unknown')}"
            )

    codebase_context = "\n".join(codebase_context_parts) or "No related codebase context found."

    return {
        "security_findings": security_findings,
        "changed_items":     changed_items,
        "dead_code":         dead_code,
        "doc_impact":        doc_impact,
        "blast_radius":      blast_radius,
        "blast_image":       blast_image,
        "coverage_score":    coverage_score,
        "codebase_context":  codebase_context,
        "change_summary":    change_summary,
    }


# ════════════════════════════════════════════════════════════════
#  STEP 3 — ONE LLM CALL → STRUCTURED JSON REVIEW
# ════════════════════════════════════════════════════════════════

REVIEW_SYSTEM_PROMPT = """You are ARIA's PR Guardian — a senior code reviewer who KNOWS the entire codebase.

You will receive:
1. The PR diff with exact line numbers
2. Pre-computed analysis: security issues, dead code, documentation impact
3. Codebase context: related files, past PRs, conventions

Your job is to produce a STRUCTURED JSON review. Do NOT write plain text.
You MUST respond with valid JSON matching this exact schema:

{
  "summary": "A clear, context-aware 3-5 sentence summary of what this PR does, WHY it matters, and how it fits into the existing codebase. Mention the specific modules and files affected. Explain the PURPOSE not just the WHAT.",
  "risk_score": "LOW | MEDIUM | HIGH | CRITICAL",
  "risk_reasons": ["reason 1", "reason 2"],
  "breaking_changes": ["description of breaking change"] or [],
  "inline_comments": [
    {
      "file": "path/to/file.py",
      "line": 42,
      "severity": "HIGH | MEDIUM | LOW | INFO",
      "category": "security | logic | style | performance | dead_code | documentation",
      "comment": "Clear explanation of the issue and WHY it matters in this codebase",
      "suggestion": "The corrected code (just the fixed line/block). Leave empty string if no simple fix."
    }
  ],
  "praise": ["Something genuinely good about this PR — be specific"]
}

CRITICAL RULES:
- Every inline_comment MUST have a real file path and real line number from the diff
- The summary MUST explain HOW this PR affects the rest of the codebase (use the context)
- Include the pre-computed security findings and dead code as inline_comments
- If a function was changed and docs mention it, add an INFO comment about doc staleness
- Add 1-2 positive comments (praise) — good coding practices, clean patterns, etc.
- Do NOT hallucinate issues — only flag things you can see in the actual diff
- Return ONLY the JSON object, no markdown fences, no extra text"""


def _review_with_llm(pr_data: dict, analysis: dict) -> dict:
    """
    ONE LLM call with all pre-computed analysis.
    Returns structured JSON review.
    All intelligence was done before this — LLM just synthesises and writes.
    """
    # Build pre-computed findings text for the LLM
    pre_findings = []

    if analysis["security_findings"]:
        pre_findings.append("PRE-COMPUTED SECURITY ISSUES (from regex scanner — these are REAL):")
        for s in analysis["security_findings"]:
            pre_findings.append(
                f"  🔒 {s['severity']}: {s['issue']} in {s['file']} at line {s['line']}"
            )

    if analysis["dead_code"]:
        pre_findings.append("\nPRE-COMPUTED DEAD CODE (functions defined but never called):")
        for d in analysis["dead_code"]:
            pre_findings.append(
                f"  💀 {d['type']} '{d['name']}' in {d['file']} at line {d['line']}"
            )

    if analysis["doc_impact"]:
        pre_findings.append("\nPRE-COMPUTED DOC STALENESS (changed functions mentioned in docs):")
        for doc in analysis["doc_impact"]:
            pre_findings.append(f"  📝 {doc['message']}")

    pre_findings_text = "\n".join(pre_findings) if pre_findings else "No issues found by pre-analysis tools."

    response = llm.invoke([
        SystemMessage(content=REVIEW_SYSTEM_PROMPT),
        HumanMessage(content=f"""
PR TITLE: {pr_data['title']}
AUTHOR: {pr_data['author']}
DESCRIPTION: {pr_data['description']}
BRANCH: {pr_data['source_branch']} → {pr_data['target_branch']}
FILES: {pr_data['files_changed']} changed | +{pr_data['lines_added']} -{pr_data['lines_removed']}
FILES LIST: {', '.join(pr_data['file_list'])}

═══ CODEBASE CONTEXT (from knowledge base) ═══
{analysis['codebase_context']}

═══ PRE-COMPUTED ANALYSIS (real findings — include these in your review) ═══
{pre_findings_text}

═══ CODE DIFF (with exact line numbers) ═══
{analysis['change_summary'][:4000]}

Write your structured JSON review now. Remember: the summary must be context-aware,
explain WHY this change matters to the existing codebase, not just WHAT changed.
""")
    ])

    # Parse JSON response
    raw = response.content.strip()

    # Clean up — remove markdown fences if LLM wrapped it
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)

    try:
        review = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("  ⚠️ LLM returned invalid JSON — falling back to text review")
        review = {
            "summary":          raw[:500],
            "risk_score":       "UNKNOWN",
            "risk_reasons":     ["Could not parse structured review"],
            "breaking_changes": [],
            "inline_comments":  [],
            "praise":           [],
        }

    return review


# ════════════════════════════════════════════════════════════════
#  STEP 4 — POST INLINE REVIEW TO GITHUB
# ════════════════════════════════════════════════════════════════

def _build_review_body(review: dict, analysis: dict, pr_data: dict) -> str:
    """Build the overall review summary that appears at the top of the PR review."""
    risk_emoji = RISK_EMOJI.get(review.get("risk_score", "UNKNOWN"), "❓")
    risk_score = review.get("risk_score", "UNKNOWN")

    sections = []

    # ── Header ────────────────────────────────────────
    sections.append("## 🤖 ARIA PR Review\n")

    # ── Summary ───────────────────────────────────────
    sections.append(f"### 📋 Summary\n{review.get('summary', 'No summary available.')}\n")

    # ── Blast Radius ──────────────────────────────────
    blast = analysis.get("blast_radius", {})
    if blast:
        sections.append("### 💥 Architectural Blast Radius\n")
        sections.append(
            f"| Metric | Value |\n"
            f"|---|---|\n"
            f"| **Affected Files** | {blast.get('total_affected', 0)} / {blast.get('total_files', 0)} ({blast.get('percent_affected', 0)}%) |\n"
            f"| **Impact Depth** | {blast.get('depth', 0)} layers |\n"
            f"| **Blast Risk** | **{blast.get('risk_level', 'UNKNOWN')}** |\n"
        )
        if analysis.get("blast_image"):
            sections.append(f"\n![Blast Radius]({analysis['blast_image']})\n")
    
    # ── Stats ─────────────────────────────────────────
    inline = review.get("inline_comments", [])
    high_count   = sum(1 for c in inline if c.get("severity") == "HIGH")
    medium_count = sum(1 for c in inline if c.get("severity") == "MEDIUM")
    low_count    = sum(1 for c in inline if c.get("severity") == "LOW")
    info_count   = sum(1 for c in inline if c.get("severity") == "INFO")

    sections.append(
        f"\n| PR Stat | Value |\n"
        f"|---|---|\n"
        f"| **Risk Score** | {risk_emoji} {risk_score} |\n"
        f"| **Test Coverage** | {analysis.get('coverage_score', 0)}% |\n"
        f"| **Files Changed** | {pr_data['files_changed']} |\n"
        f"| **Lines Added** | +{pr_data['lines_added']} |\n"
        f"| **Lines Removed** | -{pr_data['lines_removed']} |\n"
        f"| **Security Issues** | {len(analysis['security_findings'])} |\n"
        f"| **Dead Code** | {len(analysis['dead_code'])} |\n"
    )

    # ── Dead Code ─────────────────────────────────────
    dead = analysis.get("dead_code", [])
    if dead:
        sections.append("### 💀 Dead Code Detected\n")
        for d in dead:
            sections.append(f"- `{d['name']}` (Line {d['line']}) - never called in this PR context.")
        sections.append("")

    # ── Risk Reasons ──────────────────────────────────
    risk_reasons = review.get("risk_reasons", [])
    if risk_reasons:
        sections.append("### ⚠️ Risk Reasons\n" + "\n".join(f"- {r}" for r in risk_reasons) + "\n")

    # ── Breaking Changes ──────────────────────────────
    breaking = review.get("breaking_changes", [])
    if breaking:
        sections.append("### 🔴 Breaking Changes\n" + "\n".join(f"- {b}" for b in breaking) + "\n")

    # ── Doc Staleness ─────────────────────────────────
    if analysis["doc_impact"]:
        sections.append("### 📝 Documentation May Need Updating\n")
        for d in analysis["doc_impact"]:
            sections.append(f"- `{d['function']}` changed in `{d['source']}` but mentioned in `{d['doc_file']}`")
        sections.append("")

    # ── Impact Map (Mermaid) ──────────────────────────
    sections.append("### 🗺️ PR Impact Map (Blast Radius)\n")
    impact_lines = ["```mermaid", "graph TD"]
    
    blast = analysis.get("blast_radius", {})
    layers = blast.get("layers", {})
    
    # Layer 0 (Changed Files)
    impact_lines.append("    subgraph Layer0 [Changed Files]")
    for f in layers.get(0, []):
        name = f.replace("/", "_").replace("\\", "_").replace(".", "_")
        impact_lines.append(f'        {name}["📄 {f.split("/")[-1]}"]')
        impact_lines.append(f"        style {name} fill:#f96,stroke:#333,stroke-width:2px")
    impact_lines.append("    end")

    # Layer 1 (Direct Dependents)
    if 1 in layers:
        impact_lines.append("    subgraph Layer1 [Direct Dependents]")
        for f in layers[1][:10]:
            name = f.replace("/", "_").replace("\\", "_").replace(".", "_")
            impact_lines.append(f'        {name}["🧱 {f.split("/")[-1]}"]')
            impact_lines.append(f"        style {name} fill:#ff9,stroke:#333")
        impact_lines.append("    end")
        # Connections
        for f0 in layers[0]:
            n0 = f0.replace("/", "_").replace("\\", "_").replace(".", "_")
            for f1 in layers[1][:10]:
                n1 = f1.replace("/", "_").replace("\\", "_").replace(".", "_")
                impact_lines.append(f"    {n0} --> {n1}")

    # Layer 2 (Indirect)
    if 2 in layers:
        impact_lines.append("    subgraph Layer2 [Indirect Impact]")
        for f in layers[2][:10]:
            name = f.replace("/", "_").replace("\\", "_").replace(".", "_")
            impact_lines.append(f'        {name}["🌫️ {f.split("/")[-1]}"]')
        impact_lines.append("    end")
        for f1 in layers[1][:5]:
            n1 = f1.replace("/", "_").replace("\\", "_").replace(".", "_")
            for f2 in layers[2][:5]:
                n2 = f2.replace("/", "_").replace("\\", "_").replace(".", "_")
                impact_lines.append(f"    {n1} -.-> {n2}")

    impact_lines.append("```")
    sections.append("\n".join(impact_lines))
    sections.append(f"\n*Total Architectural Impact: **{blast.get('total_affected', 0)} files potentially affected** across {blast.get('depth', 0)} dependency layers.*\n")

    # ── Praise ────────────────────────────────────────
    praise = review.get("praise", [])
    if praise:
        sections.append("### 🌟 What's Good\n" + "\n".join(f"- {p}" for p in praise) + "\n")

    sections.append("---\n*Reviewed by ARIA — Autonomous Repository Intelligence Agent*")

    return "\n".join(sections)


def _post_inline_review(repo_full_name: str, pr_number: int, review: dict, analysis: dict, pr_data: dict):
    """
    Post review with INLINE comments on exact lines.
    Uses GitHub's create_review() API instead of create_issue_comment().

    For simple fixes, wraps the suggestion in a GitHub Suggested Change block
    so the author can accept it with one click.
    """
    try:
        gh      = Github(GITHUB_TOKEN)
        repo    = gh.get_repo(repo_full_name)
        pr      = repo.get_pull(pr_number)
        commit  = repo.get_commit(pr_data["head_sha"])

        # Build the overall summary body
        review_body = _build_review_body(review, analysis, pr_data)

        # Build inline comments
        valid_files = set(pr_data["file_list"])
        review_comments = []

        for c in review.get("inline_comments", []):
            file_path = c.get("file", "")
            line      = c.get("line", 0)

            # Only post comments on files that are actually in this PR
            if file_path not in valid_files:
                continue
            if not line or line < 1:
                continue

            # Build the comment body
            severity_emoji = {"HIGH": "🔴", "MEDIUM": "⚠️", "LOW": "🟡", "INFO": "ℹ️"}.get(
                c.get("severity", "INFO"), "ℹ️"
            )
            category = c.get("category", "general")

            body_parts = [f"{severity_emoji} **{c.get('severity', 'INFO')}** — _{category}_\n"]
            body_parts.append(c.get("comment", ""))

            # If there's a suggestion, wrap it in a GitHub Suggested Change block
            suggestion = c.get("suggestion", "")
            if suggestion:
                body_parts.append(f"\n```suggestion\n{suggestion}\n```")

            review_comments.append({
                "path": file_path,
                "line": line,
                "body": "\n".join(body_parts),
            })

        # Use COMMENT event — REQUEST_CHANGES fails on your own PRs
        # The inline comments with severity badges already show urgency
        event = "COMMENT"

        if review_comments:
            # Post review with inline comments
            pr.create_review(
                commit   = commit,
                body     = review_body,
                event    = event,
                comments = review_comments,
            )
            logger.info(f"  ✅ Inline review posted: {len(review_comments)} comments, event={event}")
        else:
            # No inline comments — still post the summary as a review
            pr.create_review(
                commit = commit,
                body   = review_body,
                event  = event,
            )
            logger.info(f"  ✅ Summary review posted (no inlines), event={event}")

    except Exception as e:
        logger.error(f"  ❌ GitHub review error: {e}")
        # Fallback — post as a regular comment so the review isn't lost
        try:
            pr = Github(GITHUB_TOKEN).get_repo(repo_full_name).get_pull(pr_number)
            pr.create_issue_comment(review_body)
            logger.info("  ⚠️ Fell back to issue comment (inline review failed)")
        except Exception as fallback_err:
            logger.error(f"  ❌ Fallback comment also failed: {fallback_err}")


def post_github_pr_comment(repo_full_name: str, pr_number: int, body: str):
    """
    Public helper to post a regular comment to a GitHub PR.
    Used for responding to natural language questions in PR comments.
    """
    try:
        gh   = Github(GITHUB_TOKEN)
        repo = gh.get_repo(repo_full_name)
        # Pull Request is also an Issue in GitHub API
        pr   = repo.get_issue(pr_number)
        pr.create_comment(body)
        logger.info(f"  ✅ GitHub comment posted to {repo_full_name} PR #{pr_number}")
    except Exception as e:
        logger.error(f"  ❌ Error posting GitHub PR comment: {e}")


# ════════════════════════════════════════════════════════════════
#  STEP 5 — RICH SLACK NOTIFICATION
# ════════════════════════════════════════════════════════════════

def _notify_slack(pr_data: dict, review: dict, analysis: dict, repo_name: str):
    """
    Send rich Slack notification with severity breakdown,
    security findings, dead code warnings, and doc impact.
    """
    try:
        client     = WebhookClient(SLACK_WEBHOOK_URL)
        risk_score = review.get("risk_score", "UNKNOWN")
        risk_emoji = RISK_EMOJI.get(risk_score, "❓")
        summary    = review.get("summary", "No summary")[:400]
        inline     = review.get("inline_comments", [])

        high_count   = sum(1 for c in inline if c.get("severity") == "HIGH")
        medium_count = sum(1 for c in inline if c.get("severity") == "MEDIUM")

        # Build a findings line
        findings = []
        if analysis["security_findings"]:
            findings.append(f"🔒 {len(analysis['security_findings'])} security leaks")
        if analysis["dead_code"]:
            findings.append(f"💀 {len(analysis['dead_code'])} dead functions")
        
        blast = analysis.get("blast_radius", {})
        if blast:
            findings.append(f"💥 {blast.get('total_affected', 0)} files affected")
            
        findings_text = " · ".join(findings) if findings else "No critical findings"

        blocks = [
                {
                    "type": "header",
                    "text": {"type": "plain_text", "text": "🤖 ARIA PR Review Complete", "emoji": True}
                },
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*PR:*\n<{pr_data['pr_url']}|{pr_data['title']}>"},
                        {"type": "mrkdwn", "text": f"*Author:*\n{pr_data['author']}"},
                        {"type": "mrkdwn", "text": f"*Risk Score:*\n{risk_emoji} {risk_score}"},
                        {"type": "mrkdwn", "text": f"*Coverage:*\n{analysis.get('coverage_score', 0)}%"},
                    ]
                },
                {"type": "divider"},
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"*Summary:*\n{summary}"}
                },
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"*Findings:*\n{findings_text}"}
                }
            ]

        # Add image blocks if available
        if analysis.get("blast_image"):
            blocks.append({
                "type": "image",
                "title": {"type": "plain_text", "text": "Architectural Blast Radius"},
                "image_url": analysis["blast_image"],
                "alt_text": "Blast Radius Diagram"
            })

        blocks.append({"type": "divider"})
        blocks.append({
            "type": "actions",
            "elements": [{
                "type": "button",
                "text": {"type": "plain_text", "text": "View Full Review on GitHub →"},
                "url": pr_data["pr_url"],
                "style": "primary"
            }]
        })

        client.send(
            text=f"🤖 ARIA Review: {pr_data['title']} | Risk: {risk_emoji} {risk_score}",
            blocks=blocks
        )
        logger.info("  ✅ Rich Slack notification sent")
    except Exception as e:
        logger.error(f"  ❌ Slack notification error: {e}")


# ════════════════════════════════════════════════════════════════
#  MAIN FUNCTION — FULL PR REVIEW PIPELINE
# ════════════════════════════════════════════════════════════════

def review_pr_with_context(repo_full_name: str, pr_number: int, repo_path: str = "") -> dict:
    """
    Full PR review pipeline:
    1. Fetch PR data + parse diff (ZERO LLM)
    2. Run 5 analysis tools (ZERO LLM)
    3. ONE LLM call → structured JSON review
    4. Post inline review to GitHub
    5. Send rich Slack notification
    6. Store in knowledge base

    Returns the full review dict.
    """
    logger.info(f"  🔍 PR Guardian v2 reviewing PR #{pr_number}...")

    # Step 1 — Fetch and parse
    pr_data = _get_pr_data(repo_full_name, pr_number)
    logger.info(f"  📊 PR: {pr_data['title']} by {pr_data['author']} "
                f"| {pr_data['files_changed']} files | "
                f"+{pr_data['lines_added']} -{pr_data['lines_removed']}")

    # Step 2 — Run all analysis tools (ZERO LLM)
    analysis = _run_pr_analysis(pr_data, repo_path)

    # Step 3 — ONE LLM call
    review = _review_with_llm(pr_data, analysis)
    logger.info(f"  🧠 Review generated: risk={review.get('risk_score')}, "
                f"{len(review.get('inline_comments', []))} inline comments")

    # Step 4 — Post to GitHub
    _post_inline_review(repo_full_name, pr_number, review, analysis, pr_data)

    # Step 5 — Notify Slack
    _notify_slack(pr_data, review, analysis, repo_full_name)

    # Step 6 — Store in knowledge base
    kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)
    kb.store_pr_review(
        pr_number = pr_number,
        title     = pr_data["title"],
        review    = review.get("summary", ""),
        risk      = review.get("risk_score", "UNKNOWN"),
    )

    return {
        "review":   review,
        "analysis": analysis,
        "pr_data":  pr_data,
    }


# ════════════════════════════════════════════════════════════════
#  LANGGRAPH NODE
# ════════════════════════════════════════════════════════════════

def pr_guardian_agent(state: ARIAState) -> ARIAState:
    """
    LangGraph Node: PR Guardian Agent v2

    Runs the full PR review pipeline:
    - Diff parsing, security scan, dead code, doc staleness (ZERO LLM)
    - ONE LLM call for structured JSON review
    - Inline GitHub comments on exact lines
    - Rich Slack notification
    """
    pr_number = state.get("current_pr_number", 0)
    repo_name = state["repo_name"]
    repo_path = state.get("repo_path", "")

    logger.info(f"🛡️ PR Guardian v2 starting for PR #{pr_number}")
    state["current_step"] = "reviewing_pr"

    result = review_pr_with_context(repo_name, pr_number, repo_path)

    # Update state with all findings
    review   = result["review"]
    analysis = result["analysis"]

    state["pr_review_text"]     = review.get("summary", "")
    state["pr_inline_comments"] = review.get("inline_comments", [])
    state["pr_security_diff"]   = analysis["security_findings"]
    state["pr_dead_code"]       = analysis["dead_code"]
    state["pr_doc_impact"]      = analysis["doc_impact"]
    state["blast_radius"]       = analysis["blast_radius"]
    state["blast_image"]        = analysis["blast_image"]
    state["pr_active"]          = True
    state["current_step"]       = "pr_review_complete"

    inline = review.get("inline_comments", [])
    state["messages"].append(
        f"PR #{pr_number} reviewed (v2). "
        f"Risk: {review.get('risk_score', 'UNKNOWN')}. "
        f"Inline comments: {len(inline)}. "
        f"Security: {len(analysis['security_findings'])}. "
        f"Dead code: {len(analysis['dead_code'])}. "
        f"Doc impact: {len(analysis['doc_impact'])}."
    )

    logger.info(f"✅ PR Guardian v2 complete for PR #{pr_number}")
    return state
