"""
agents/qa_agent.py (ARIA v2)
-----------------------------
Agent 3 — Agentic RAG Q&A

OLD way: question → search one collection → Groq answers
NEW way: question → agent CLASSIFIES question type
                  → agent DECIDES which collection to search
                  → agent EVALUATES confidence of results
                  → agent SEARCHES AGAIN if confidence low
                  → Groq called ONCE only to write the answer

This is Agentic RAG — the agent controls the retrieval.
RAG is a tool the agent uses. Not a fixed pipeline.
"""

import logging
import re
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from memory.knowledge_base import KnowledgeBase
from config.settings import (
    GROQ_API_KEY, LLM_MODEL, LLM_TEMPERATURE,
    LLM_MAX_TOKENS, KNOWLEDGE_BASE_DIR
)
from state.aria_state import ARIAState

logger = logging.getLogger(__name__)

llm = ChatGroq(
    api_key     = GROQ_API_KEY,
    model_name  = LLM_MODEL,
    temperature = LLM_TEMPERATURE,
    max_tokens  = 800
)


# ════════════════════════════════════════════════════════════════
#  STEP 1 — AGENT CLASSIFIES THE QUESTION
#  No Groq needed — rule based classification
# ════════════════════════════════════════════════════════════════

def classify_question(question: str) -> str:
    """
    Agent classifies what kind of question this is.
    Decides which knowledge collection to search.
    ZERO Groq calls — pure agent reasoning.
    """
    q = question.lower()

    if any(w in q for w in ["security", "secret", "password", "vulnerability", "hack", "safe", "injection"]):
        return "security"

    elif any(w in q for w in ["test", "coverage", "tested", "unittest", "pytest"]):
        return "test_coverage"

    elif any(w in q for w in ["depends", "import", "connect", "uses", "linked", "relationship", "calls"]):
        return "dependency"

    elif any(w in q for w in ["pr", "pull request", "review", "past", "history", "previous", "before"]):
        return "pr_history"

    elif any(w in q for w in ["module", "folder", "directory", "package", "structure"]):
        return "modules"

    else:
        return "files"


# ════════════════════════════════════════════════════════════════
#  STEP 2 — AGENT SEARCHES THE RIGHT COLLECTION
#  Based on its classification decision
# ════════════════════════════════════════════════════════════════

def agent_search(question: str, question_type: str, kb: KnowledgeBase) -> list:
    """
    Agent searches the right collection based on question type.
    If confidence is low it searches additional collections.
    ZERO Groq calls — agent controls retrieval.
    """
    results = []

    # Primary search based on question type
    if question_type == "security":
        results = kb.search(question, "codebase_files", n_results=5)
        # Filter for security related files
        results = [r for r in results if "security" in r.get("metadata", {}).get("module", "").lower()] or results

    elif question_type == "pr_history":
        results = kb.search(question, "pr_history", n_results=5)

    elif question_type == "modules":
        results = kb.search(question, "codebase_modules", n_results=5)

    elif question_type == "dependency":
        # Search both files and modules for dependency questions
        file_results   = kb.search(question, "codebase_files",   n_results=3)
        module_results = kb.search(question, "codebase_modules",  n_results=3)
        results        = file_results + module_results

    else:
        # General file question
        results = kb.search(question, "codebase_files", n_results=4)

    # Agent evaluates confidence — if low, search more
    if len(results) < 2:
        logger.info("  🔄 Low confidence — searching additional collections")
        extra = kb.search(question, "codebase_modules", n_results=3)
        results = results + extra

    return results


# ════════════════════════════════════════════════════════════════
#  STEP 3 — AGENT BUILDS CONTEXT FROM RESULTS
#  Structures findings before passing to Groq
# ════════════════════════════════════════════════════════════════

def build_context(results: list, question_type: str) -> str:
    """
    Agent structures the search results into clean context.
    ZERO Groq calls.
    """
    if not results:
        return "No relevant files found in the knowledge base."

    context_parts = []

    for r in results:
        meta = r.get("metadata", {})

        if question_type == "pr_history":
            context_parts.append(
                f"PR #{meta.get('pr_number', '?')}: {meta.get('title', '')}\n"
                f"Risk: {meta.get('risk', 'unknown')}"
            )
        elif question_type == "modules":
            context_parts.append(
                f"Module: {meta.get('module_name', meta.get('module', 'unknown'))}\n"
                f"Purpose: {meta.get('purpose', meta.get('description', ''))}"
            )
        else:
            context_parts.append(
                f"File: {meta.get('file_path', 'unknown')}\n"
                f"Module: {meta.get('module', 'unknown')}\n"
                f"Description: {meta.get('description', '')}\n"
                f"Preview: {meta.get('content_preview', '')[:200]}"
            )

    return "\n\n".join(context_parts)


# ════════════════════════════════════════════════════════════════
#  MAIN Q&A FUNCTION — Agentic RAG
# ════════════════════════════════════════════════════════════════

def answer_question(question: str, developer_name: str = "Developer", additional_context: str = "", repo_path: str = "") -> str:
    """
    Agentic RAG Q&A:
    1. Agent classifies question (ZERO Groq)
    2. Agent searches right collection (ZERO Groq)
    3. Agent evaluates confidence (ZERO Groq)
    4. Agent builds context (includes additional_context if provided)
    5. Groq called ONCE to write the answer
    """
    try:
        logger.info(f"  ❓ Agentic RAG Q&A: {question}")

        kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)

        # Step 1 — Agent classifies (ZERO Groq)
        question_type = classify_question(question)
        logger.info(f"  🧠 Agent classified as: {question_type}")

        # Step 2 — Agent searches right collection (ZERO Groq)
        results = agent_search(question, question_type, kb)
        logger.info(f"  🔍 Found {len(results)} relevant results from KB")

        # Step 3 — Agent builds context (ZERO Groq)
        base_context = build_context(results, question_type)
        
        # Combine KB results with explicit additional context (e.g. Current PR analysis)
        full_context = f"{additional_context}\n\n{base_context}".strip()

        # Step 4 — Groq called ONCE to write the answer
        response = llm.invoke([
            SystemMessage(content=f"""You are ARIA, a codebase intelligence assistant.
Answer the developer's question using the codebase context provided.
Always include exact file paths when relevant.
Keep answer under 150 words. Be direct and helpful.
Address the developer as {developer_name}.
If additional context about a 'Current PR' is provided, prioritize it.
"""),
            HumanMessage(content=f"""Question: {question}

Codebase context:
{full_context}

Answer based on this context. If not found, say so honestly.""")
        ])

        answer = response.content.strip()
        logger.info(f"  ✅ Answered ({len(answer)} chars) — 1 Groq call used")
        return answer

    except Exception as e:
        logger.error(f"Q&A error: {e}")
        return "Sorry, I had trouble finding that. Try asking more specifically."


# ════════════════════════════════════════════════════════════════
#  LANGGRAPH NODE
# ════════════════════════════════════════════════════════════════

def qa_agent(state: ARIAState) -> ARIAState:
    """LangGraph Node: Agentic RAG Q&A Agent"""
    logger.info("💬 Q&A Agent (Agentic RAG) activating...")
    state["current_step"] = "qa_active"

    if state.get("last_question"):
        answer = answer_question(
            question       = state["last_question"],
            developer_name = state.get("developer_name", "Developer")
        )
        state["last_answer"] = answer
        state["messages"].append(f"Q&A answered using Agentic RAG: {state['last_question'][:50]}...")

    state["qa_active"]    = True
    state["current_step"] = "qa_complete"
    state["messages"].append("Q&A Agent ready — Agentic RAG active")

    return state
