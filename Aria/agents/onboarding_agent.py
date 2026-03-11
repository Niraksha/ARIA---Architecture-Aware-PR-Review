"""
agents/onboarding_agent.py (ARIA v3)
--------------------------------------
Agent 2 — Onboarding Agent (AGENTIC UPGRADE)

OLD way: Scanner data → 1 LLM call → send plan to Slack. Too simple.
NEW way: 3-stage autonomous pipeline:
  Stage 1 — Risk Assessment:  Agent decides starting zone (ZERO Groq)
  Stage 2 — Path Builder:     Agent builds personalised week-by-week curriculum (1 Groq call)
  Stage 3 — Knowledge Seeder: Agent pre-populates Q&A KB with beginner questions (ZERO Groq)

Total Groq calls: 1  (only Stage 2)
"""

import logging
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from slack_sdk.webhook import WebhookClient
from memory.knowledge_base import KnowledgeBase
from config.settings import (
    GROQ_API_KEY, LLM_MODEL, LLM_TEMPERATURE, KNOWLEDGE_BASE_DIR,
    LLM_MAX_TOKENS
)
from state.aria_state import ARIAState

logger = logging.getLogger(__name__)

llm = ChatGroq(
    api_key     = GROQ_API_KEY,
    model_name  = LLM_MODEL,
    temperature = LLM_TEMPERATURE,
    max_tokens  = LLM_MAX_TOKENS
)


# ════════════════════════════════════════════════════════════════
#  STAGE 1 — RISK ASSESSMENT (ZERO Groq)
#  Agent autonomously decides the developer's starting zone
# ════════════════════════════════════════════════════════════════

def _stage1_risk_assessment(state: ARIAState) -> dict:
    """
    Agent decides which learning zone the developer should start in.
    Based on the REAL risk analysis from the Scanner.
    ZERO Groq calls — pure agent reasoning.
    """
    logger.info("  🧠 Stage 1: Risk Assessment (ZERO Groq)")

    reasoning      = state.get("reasoning", {})
    risk_level     = state.get("risk_level", "UNKNOWN")
    security_issues = state.get("security_issues", [])
    key_files      = state.get("key_files", [])
    modules        = state.get("modules_found", [])

    high_sec = reasoning.get("high_security", 0)
    med_sec  = reasoning.get("medium_security", 0)
    coverage = reasoning.get("coverage_percent", 0)
    critical = reasoning.get("critical_files", [])

    # Agent decision tree — autonomous reasoning
    if risk_level == "HIGH" or high_sec > 2:
        starting_zone = "SECURITY_FIRST"
        priority_modules = [m for m in modules if any(
            "service" in f.lower() or "route" in f.lower() or "auth" in f.lower()
            for f in m.get("files", [])
        )]
        focus_message = (
            f"⚠️ This codebase has {high_sec} HIGH severity security issues. "
            f"The developer MUST understand security patterns before touching any code."
        )
        week1_focus = "Security patterns & vulnerability review"
    elif coverage < 40:
        starting_zone = "TESTING_FIRST"
        priority_modules = [m for m in modules if any(
            "test" in f.lower() for f in m.get("files", [])
        )]
        focus_message = (
            f"🧪 Test coverage is only {coverage}%. "
            f"The developer should learn testing conventions before adding new code."
        )
        week1_focus = "Testing framework & writing test cases"
    elif len(critical) > 3:
        starting_zone = "ARCHITECTURE_FIRST"
        priority_modules = [m for m in modules if m["name"] in [c.split("/")[0] for c in critical if "/" in c]]
        focus_message = (
            f"🏗️ There are {len(critical)} critical files (imported by many modules). "
            f"The developer must understand the architecture before making changes."
        )
        week1_focus = "Architecture overview & critical file walkthrough"
    else:
        starting_zone = "STANDARD"
        priority_modules = modules[:3]
        focus_message = (
            f"✅ Codebase is in good shape. "
            f"The developer can follow the standard learning path."
        )
        week1_focus = "Project overview & core module exploration"

    assessment = {
        "starting_zone":    starting_zone,
        "focus_message":    focus_message,
        "week1_focus":      week1_focus,
        "priority_modules": [m["name"] for m in priority_modules[:5]],
        "critical_files":   critical[:5],
        "security_count":   high_sec + med_sec,
        "coverage":         coverage,
        "risk_level":       risk_level,
    }

    logger.info(f"    Starting Zone: {starting_zone}")
    logger.info(f"    Focus: {focus_message[:80]}...")
    return assessment


# ════════════════════════════════════════════════════════════════
#  STAGE 2 — PERSONALISED PATH BUILDER (1 Groq call)
#  Uses assessment from Stage 1 to build curriculum
# ════════════════════════════════════════════════════════════════

def _stage2_path_builder(
    developer_name: str,
    repo_name:      str,
    codebase_summary: str,
    modules:        list,
    key_files:      list,
    assessment:     dict
) -> str:
    """
    ONE Groq call with RICH context from Stage 1 assessment.
    Builds a 4-week personalised learning plan.
    """
    logger.info("  📝 Stage 2: Path Builder (1 Groq call)")

    module_list    = "\n".join([f"- {m['name']}: {len(m.get('files', []))} files" for m in modules[:8]])
    key_files_list = "\n".join([f"- {f}" for f in key_files[:10]])
    critical_files = "\n".join([f"- {f}" for f in assessment.get("critical_files", [])[:5]])
    priority_mods  = "\n".join([f"- {m}" for m in assessment.get("priority_modules", [])])

    response = llm.invoke([
        SystemMessage(content="""You are a senior developer creating a personalised onboarding plan.
You have REAL analysis data from code tools — use it to make the plan specific and accurate.
Format it with clear weeks, goals, and specific file names.
Include security warnings and critical files prominently.
Maximum 400 words. Be friendly but specific."""),

        HumanMessage(content=f"""
New Developer: {developer_name}
Repository: {repo_name}

=== AGENT RISK ASSESSMENT (Stage 1) ===
Starting Zone: {assessment['starting_zone']}
Focus: {assessment['focus_message']}
Week 1 Priority: {assessment['week1_focus']}
Risk Level: {assessment['risk_level']}
Security Issues: {assessment['security_count']}
Test Coverage: {assessment['coverage']}%

Priority Modules to Learn First:
{priority_mods or 'Standard order'}

CRITICAL FILES (must understand first):
{critical_files or 'None identified'}

=== CODEBASE DATA ===
{(codebase_summary or 'No summary available')[:500]}

All Modules:
{module_list}

Key Files:
{key_files_list}

Create a 4-week personalised onboarding plan for {developer_name}.
Start with Week 1 focused on: {assessment['week1_focus']}.
Include the priority modules and critical files prominently.
Make it specific to this codebase using the real data above.
""")
    ])

    return response.content.strip()


# ════════════════════════════════════════════════════════════════
#  STAGE 3 — KNOWLEDGE SEEDER (ZERO Groq)
#  Pre-populates the Q&A knowledge base with beginner questions
# ════════════════════════════════════════════════════════════════

def _stage3_knowledge_seeder(
    developer_name: str,
    repo_name:      str,
    modules:        list,
    key_files:      list,
    assessment:     dict
) -> list:
    """
    Agent pre-populates the KB with "beginner questions" so the
    new developer can immediately ask relevant questions.
    ZERO Groq calls — templates + codebase data.
    """
    logger.info("  🌱 Stage 3: Knowledge Seeder (ZERO Groq)")

    kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)

    # Generate contextual beginner questions based on the codebase
    seed_questions = []

    # Module-based questions
    for mod in modules[:5]:
        q = f"What does the {mod['name']} module do?"
        seed_questions.append(q)

    # Key-file questions
    for f in key_files[:5]:
        filename = f.split("/")[-1] if "/" in f else f.split("\\")[-1] if "\\" in f else f
        q = f"What is the purpose of {filename}?"
        seed_questions.append(q)

    # Zone-specific questions
    zone = assessment.get("starting_zone", "STANDARD")
    if zone == "SECURITY_FIRST":
        seed_questions.extend([
            "What are the security vulnerabilities in this codebase?",
            "Which files contain hardcoded secrets?",
            "How should I handle authentication in this project?",
        ])
    elif zone == "TESTING_FIRST":
        seed_questions.extend([
            "How do I run the tests in this project?",
            "Which modules are missing test coverage?",
            "What testing framework does this project use?",
        ])
    elif zone == "ARCHITECTURE_FIRST":
        seed_questions.extend([
            "What is the overall architecture of this project?",
            "Which files are the most critical and why?",
            "How do the modules depend on each other?",
        ])
    else:
        seed_questions.extend([
            "How is this project structured?",
            "What are the main features of this codebase?",
            "Where should I start exploring the code?",
        ])

    # Store seeds in KB for the Q&A agent
    for q in seed_questions:
        kb.store_file(
            file_path   = f"onboarding_seed:{q[:50]}",
            content     = q,
            description = f"Beginner question for {developer_name}: {q}",
            module      = "onboarding_seeds"
        )

    logger.info(f"    Seeded {len(seed_questions)} beginner questions into KB")
    return seed_questions


# ════════════════════════════════════════════════════════════════
#  SLACK NOTIFICATION — Rich onboarding message
# ════════════════════════════════════════════════════════════════

def _send_to_slack(
    developer_name: str,
    plan:           str,
    repo_name:      str,
    assessment:     dict,
    seed_questions: list
):
    """Send enriched onboarding plan to Slack with assessment data."""
    try:
        from config.settings import SLACK_WEBHOOK_URL, SLACK_BOT_TOKEN, BASE_URL
        client  = WebhookClient(SLACK_WEBHOOK_URL)
        preview = plan[:700] + "..." if len(plan) > 700 else plan

        risk_emoji = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🔴"}.get(
            assessment.get("risk_level", "UNKNOWN"), "⚪"
        )
        zone = assessment.get("starting_zone", "STANDARD")
        zone_emoji = {
            "SECURITY_FIRST": "🔒", "TESTING_FIRST": "🧪",
            "ARCHITECTURE_FIRST": "🏗️", "STANDARD": "📚"
        }.get(zone, "📚")

        # Build suggested questions text
        suggested = "\n".join([f"• _{q}_" for q in seed_questions[:4]])

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"🎉 Welcome to the team, {developer_name}!", "emoji": True}
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Repository:*\n{repo_name}"},
                    {"type": "mrkdwn", "text": f"*Codebase Risk:*\n{risk_emoji} {assessment.get('risk_level', 'UNKNOWN')}"},
                    {"type": "mrkdwn", "text": f"*Starting Zone:*\n{zone_emoji} {zone}"},
                    {"type": "mrkdwn", "text": f"*Security Issues:*\n{assessment.get('security_count', 0)}"},
                ]
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*🧠 Agent Assessment:*\n{assessment.get('focus_message', '')}"}
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Your Personalised Plan:*\n```{preview}```"}
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*💡 Try asking ARIA:*\n{suggested}"}
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": "💬 *Ask me anything anytime:*\nType `@ARIA` followed by your question in any channel."}
            }
        ]

        # Add visual context if BASE_URL is set
        if BASE_URL:
            blocks.insert(-1, {"type": "divider"})
            blocks.insert(-1, {
                "type": "image",
                "title": {"type": "plain_text", "text": "Project Architecture Flowchart"},
                "image_url": f"{BASE_URL.rstrip('/')}/reports/project_architecture.png",
                "alt_text": "Architecture Diagram"
            })
            blocks.insert(-1, {
                "type": "image",
                "title": {"type": "plain_text", "text": "Codebase Risk Heatmap"},
                "image_url": f"{BASE_URL.rstrip('/')}/reports/risk_heatmap.png",
                "alt_text": "Risk Heatmap"
            })

        from slack_sdk import WebClient
        client = WebClient(token=SLACK_BOT_TOKEN)
        client.chat_postMessage(
            channel = "social",  # Or get from state
            text    = f"🎉 Welcome {developer_name}! Your ARIA onboarding plan is ready.",
            blocks  = blocks
        )
        logger.info(f"✅ Onboarding plan sent to Slack for {developer_name}")

    except Exception as e:
        logger.error(f"Slack error: {e}")


# ════════════════════════════════════════════════════════════════
#  MAIN ONBOARDING AGENT — LangGraph Node (3-Stage Agentic)
# ════════════════════════════════════════════════════════════════

def onboarding_agent(state: ARIAState) -> ARIAState:
    """
    LangGraph Node: Onboarding Agent v3 (Agentic)

    3-stage autonomous pipeline:
    Stage 1 — Risk Assessment    (ZERO Groq) — Agent decides starting zone
    Stage 2 — Path Builder       (1 Groq)    — Builds personalised curriculum
    Stage 3 — Knowledge Seeder   (ZERO Groq) — Pre-populates Q&A for new dev
    """
    logger.info(f"🎓 Onboarding Agent v3 (Agentic) starting for: {state['developer_name']}")
    state["current_step"] = "onboarding"

    # ── STAGE 1: Risk Assessment (ZERO Groq) ─────────
    assessment = _stage1_risk_assessment(state)
    logger.info(f"  ✅ Stage 1 complete: Zone = {assessment['starting_zone']}")

    # ── STAGE 2: Path Builder (1 Groq call) ──────────
    plan = _stage2_path_builder(
        developer_name   = state["developer_name"],
        repo_name        = state["repo_name"],
        codebase_summary = state["codebase_summary"],
        modules          = state["modules_found"],
        key_files        = state["key_files"],
        assessment       = assessment
    )
    logger.info(f"  ✅ Stage 2 complete: Plan generated ({len(plan)} chars)")

    # ── STAGE 3: Knowledge Seeder (ZERO Groq) ────────
    seed_questions = _stage3_knowledge_seeder(
        developer_name = state["developer_name"],
        repo_name      = state["repo_name"],
        modules        = state["modules_found"],
        key_files      = state["key_files"],
        assessment     = assessment
    )
    logger.info(f"  ✅ Stage 3 complete: {len(seed_questions)} questions seeded")

    # ── Send to Slack ────────────────────────────────
    _send_to_slack(
        developer_name = state["developer_name"],
        plan           = plan,
        repo_name      = state["repo_name"],
        assessment     = assessment,
        seed_questions = seed_questions
    )

    # ── Update state ─────────────────────────────────
    state["onboarding_complete"] = True
    state["onboarding_plan"]     = plan
    state["current_step"]        = "onboarding_complete"
    state["messages"].append(
        f"Onboarding v3 complete. "
        f"Zone: {assessment['starting_zone']}. "
        f"Risk: {assessment['risk_level']}. "
        f"Security: {assessment['security_count']}. "
        f"Seeded {len(seed_questions)} beginner questions."
    )

    return state
