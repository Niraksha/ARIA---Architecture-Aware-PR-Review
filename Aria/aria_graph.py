
import logging
from langgraph.graph import StateGraph, END
from state.aria_state import ARIAState
from agents.scanner_agent     import scanner_agent
from agents.onboarding_agent  import onboarding_agent
from agents.qa_agent          import qa_agent
from agents.pr_guardian_agent import pr_guardian_agent
from agents.visualiser_agent  import visualiser_agent
from agents.reporter_agent    import reporter_agent

logger = logging.getLogger(__name__)

# ════════════════════════════════════════════════════════════════
#  ROUTING FUNCTIONS
# ════════════════════════════════════════════════════════════════

def route_after_start(state: ARIAState) -> str:
    """Decides which workflow to run."""
    current_step = state.get("current_step", "")
    if current_step == "new_developer":
        return "scanner"
    elif current_step == "pr_opened":
        return "pr_guardian"
    elif current_step == "question_asked":
        return "qa"
    return END

def route_after_scanner(state: ARIAState) -> str:
    """Scanner -> Visualiser."""
    return "visualiser" if state.get("scan_complete") else END

def route_after_visualiser(state: ARIAState) -> str:
    """Visualiser -> Onboarding or Reporter."""
    if state.get("pr_active"):
        return "reporter"
    return "onboarding"

def route_after_onboarding(state: ARIAState) -> str:
    """Onboarding -> QA."""
    return "qa" if state.get("onboarding_complete") else END

def route_after_pr_guardian(state: ARIAState) -> str:
    """PR Guardian -> Visualiser."""
    return "visualiser"

def route_after_reporter(state: ARIAState) -> str:
    """Reporter -> END."""
    return END

# ════════════════════════════════════════════════════════════════
#  BUILD THE LANGGRAPH
# ════════════════════════════════════════════════════════════════

def build_aria_graph():
    """Builds the full ARIA multi-agent LangGraph."""
    graph = StateGraph(ARIAState)

    # Nodes
    graph.add_node("scanner",     scanner_agent)
    graph.add_node("onboarding",  onboarding_agent)
    graph.add_node("qa",          qa_agent)
    graph.add_node("pr_guardian", pr_guardian_agent)
    graph.add_node("visualiser",  visualiser_agent)
    graph.add_node("reporter",    reporter_agent)
    graph.add_node("start",       lambda x: x) # Entry dummy

    # Entry
    graph.set_entry_point("start")

    # Routing
    graph.add_conditional_edges("start", route_after_start, {
        "scanner":     "scanner",
        "pr_guardian": "pr_guardian",
        "qa":          "qa",
        END:           END
    })

    graph.add_conditional_edges("scanner",    route_after_scanner,    {"visualiser": "visualiser", END: END})
    graph.add_conditional_edges("visualiser", route_after_visualiser, {"onboarding": "onboarding", "reporter": "reporter"})
    graph.add_conditional_edges("onboarding", route_after_onboarding, {"qa": "qa", END: END})
    graph.add_conditional_edges("pr_guardian", route_after_pr_guardian, {"visualiser": "visualiser"})
    graph.add_edge("reporter", END)
    graph.add_edge("qa",       END)

    return graph.compile()

# ════════════════════════════════════════════════════════════════
#  WORKFLOW RUNNERS
# ════════════════════════════════════════════════════════════════

def run_onboarding_workflow(
    developer_name:   str,
    developer_slack_id: str,
    repo_path:        str,
    repo_name:        str
) -> ARIAState:
    """Run full onboarding: Scanner → Visualiser → Onboarding → QA"""
    logger.info(f"🚀 ARIA Onboarding Workflow Starting for {developer_name}")
    
    compiled = build_aria_graph()
    initial_state: ARIAState = {
        "developer_name":      developer_name,
        "developer_slack_id":  developer_slack_id,
        "repo_path":           repo_path,
        "repo_name":           repo_name,
        "scan_complete":       False,
        "knowledge_base_path": "",
        "codebase_summary":    "",
        "modules_found":       [],
        "total_files":         0,
        "key_files":           [],
        "security_issues":     [],
        "dependency_map":      {},
        "risk_level":          "",
        "reasoning":           {},
        "codebase_visual_report": "",
        "onboarding_complete": False,
        "onboarding_plan":     "",
        "week_topics":         [],
        "qa_active":           False,
        "last_question":       "",
        "last_answer":         "",
        "pr_active":           False,
        "current_pr_number":   0,
        "pr_review_text":      "",
        "pr_inline_comments":  [],
        "pr_security_diff":    [],
        "pr_dead_code":        [],
        "pr_doc_impact":       [],
        "blast_radius":        {},
        "blast_image":         "",
        "current_step":        "new_developer",
        "errors":              [],
        "messages":            [],
    }
    return compiled.invoke(initial_state)

def run_pr_review_workflow(
    repo_name: str,
    pr_number: int,
    repo_path: str = ""
) -> ARIAState:
    """Run full PR review: PR Guardian → Visualiser → Reporter"""
    logger.info(f"🛡️ ARIA PR Review Workflow Starting for PR #{pr_number}")
    
    compiled = build_aria_graph()
    initial_state: ARIAState = {
        "developer_name":      "PR Author",
        "developer_slack_id":  "",
        "repo_path":           repo_path,
        "repo_name":           repo_name,
        "scan_complete":       False,
        "knowledge_base_path": "",
        "codebase_summary":    "",
        "modules_found":       [],
        "total_files":         0,
        "key_files":           [],
        "security_issues":     [],
        "dependency_map":      {},
        "risk_level":          "",
        "reasoning":           {},
        "codebase_visual_report": "",
        "onboarding_complete": False,
        "onboarding_plan":     "",
        "week_topics":         [],
        "qa_active":           False,
        "last_question":       "",
        "last_answer":         "",
        "pr_active":           False,
        "current_pr_number":   pr_number,
        "pr_review_text":      "",
        "pr_inline_comments":  [],
        "pr_security_diff":    [],
        "pr_dead_code":        [],
        "pr_doc_impact":       [],
        "blast_radius":        {},
        "blast_image":         "",
        "current_step":        "pr_opened",
        "errors":              [],
        "messages":            [],
    }
    return compiled.invoke(initial_state)
