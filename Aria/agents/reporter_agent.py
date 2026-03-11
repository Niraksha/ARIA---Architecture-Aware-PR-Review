
import logging
from state.aria_state import ARIAState

logger = logging.getLogger(__name__)

def reporter_agent(state: ARIAState) -> ARIAState:
    """
    LangGraph Node: Reporter Agent
    Final step: Posts all findings and visuals to GitHub and Slack.
    """
    logger.info("📢 Reporter Agent activating...")
    state["current_step"] = "reporting"
    state["messages"].append("Reporter Agent: Finalizing and posting reports...")

    try:
        if state.get("pr_active"):
            # ── PR Review Reporting ──
            from agents.pr_guardian_agent import _post_inline_review, _notify_slack, Github, GITHUB_TOKEN
            
            pr_num    = state.get("current_pr_number", 0)
            repo_name = state["repo_name"]
            
            # Reconstruction of internal dictionaries needed by the legacy posting functions
            review = {
                "summary":          state.get("pr_review_text", ""),
                "inline_comments":  state.get("pr_inline_comments", []),
                "risk_score":       state.get("risk_level", "UNKNOWN"),
                "risk_reasons":     [], # Ideally these were in state
                "breaking_changes": []
            }
            analysis = {
                "security_findings": state.get("pr_security_diff", []),
                "dead_code":         state.get("pr_dead_code", []),
                "doc_impact":        state.get("pr_doc_impact", []),
                "blast_radius":      state.get("blast_radius", {}),
                "blast_image":       state.get("blast_image", ""),
                "coverage_score":    0 # Simulating
            }
            pr_data = {
                "pr_number": pr_num,
                "title":     "PR Update", # Simulating
                "author":    "Developer",
                "pr_url":    f"https://github.com/{repo_name}/pull/{pr_num}",
                "file_list": []
            }

            # 1. Update Review Body with Visual Link and Affected Files
            impact_text = ""
            if state.get("blast_radius"):
                affected = state["blast_radius"].get("layers", {}).get(1, [])
                if affected:
                    impact_text = "\n### 💥 Architectural Blast Radius (Affected Files)\n"
                    impact_text += "Changing the files in this PR will directly affect:\n"
                    for f in affected[:5]: # Show top 5
                        impact_text += f"- `{f}`\n"
                    if len(affected) > 5:
                        impact_text += f"- ... and {len(affected) - 5} more.\n"
            
            if state.get("blast_image"):
                logger.info(f"  🖼️ Embedding blast radius visual: {state['blast_image']}")
                visual_markdown = f"\n\n### 🗺️ Impact Map\n![Blast Radius]({state['blast_image']})\n\n"
                review["summary"] += impact_text + visual_markdown + "_Generated autonomously by ARIA Visualiser Agent._"
            else:
                review["summary"] += impact_text

            # 2. Post to GitHub
            _post_inline_review(repo_name, pr_num, review, analysis, pr_data)
            
            # 3. Post to Slack
            _notify_slack(pr_data, review, analysis, repo_name)
            
            logger.info(f"  ✅ PR Review reported to GitHub and Slack for PR #{pr_num}")

        logger.info("  ✅ Reporter Agent complete.")
        state["messages"].append("Reporter Agent: All reports delivered successfully.")

    except Exception as e:
        logger.error(f"  ❌ Reporter Agent error: {e}")
        state["errors"].append(f"Reporter Error: {str(e)}")

    state["current_step"] = "reporting_complete"
    return state
