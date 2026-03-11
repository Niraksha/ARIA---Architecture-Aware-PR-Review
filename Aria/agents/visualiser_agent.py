
import logging
import os
from state.aria_state import ARIAState
from agents.visualizer import generate_all_visuals, generate_blast_radius_diagram
from config.settings import BASE_URL

logger = logging.getLogger(__name__)

def visualiser_agent(state: ARIAState) -> ARIAState:
    """
    LangGraph Node: Visualiser Agent
    Autonomously generates rich diagrams based on analysis results.
    """
    logger.info("🎨 Visualiser Agent activating...")
    state["current_step"] = "visualising"
    state["messages"].append("Visualiser Agent: Generating architectural insights and risk heatmaps...")

    try:
        # ── Data Fetching ──
        modules         = state.get("modules_found", [])
        dependency_map  = state.get("dependency_map", {})
        security_issues = state.get("security_issues", [])
        reasoning       = state.get("reasoning", {})
        repo_name       = state.get("repo_name", "Project")
        test_coverage   = reasoning.get("coverage_percent", 0)

        # ── 1. Codebase Visuals (Onboarding / General) ──
        logger.info(f"  📊 Rendering codebase internals for {repo_name}...")
        generate_all_visuals(
            modules_list    = modules,
            dependency_map  = dependency_map,
            security_issues = security_issues,
            reasoning       = reasoning,
            repo_name       = repo_name,
            test_coverage   = test_coverage
        )

        # ── 2. PR Specific Visuals ──
        if state.get("pr_active") and state.get("blast_radius"):
            pr_num = state.get("current_pr_number", 0)
            logger.info(f"  💥 Rendering PR Impact Map for PR #{pr_num}...")
            
            image_name = f"blast_pr_{pr_num}.png"
            output_dir = os.path.join(os.getcwd(), "reports")
            os.makedirs(output_dir, exist_ok=True)
            output_path = os.path.join(output_dir, image_name)
            
            # Simple heuristic for center file if not provided
            blast_radius = state["blast_radius"]
            center_file  = "PR_Changes"
            if blast_radius.get("layers", {}).get(0):
                center_file = blast_radius["layers"][0][0]
            
            generate_blast_radius_diagram(blast_radius, center_file, output_path=output_path)
            
            if BASE_URL:
                state["blast_image"] = f"{BASE_URL.rstrip('/')}/reports/{image_name}"
                logger.info(f"  🔗 Visual linked: {state['blast_image']}")

        logger.info("  ✅ Visualiser Agent complete.")
        state["messages"].append("Visualiser Agent: All diagrams rendered and ready for display.")

    except Exception as e:
        logger.error(f"  ❌ Visualiser Agent error: {e}")
        state["errors"].append(f"Visualiser Error: {str(e)}")

    state["current_step"] = "visualising_complete"
    return state
