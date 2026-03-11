"""
webhook_server.py
-----------------
Makes ARIA fully autonomous.

Without this file: you run commands manually
With this file:    ARIA wakes up on its own when things happen

Events ARIA listens for:
- GitHub PR opened    → automatically reviews it
- GitHub PR closed    → analyses why it was rejected
- GitHub push         → re-scans codebase if major changes
- Slack @mention      → answers question automatically
- Slack member joined → starts onboarding automatically

Run this once and ARIA runs forever:
  python webhook_server.py
"""

import hmac
import hashlib
import logging
import os
import threading
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slack_bolt import App
from slack_bolt.adapter.fastapi import SlackRequestHandler
from config.settings import (
    GITHUB_WEBHOOK_SECRET,
    SLACK_BOT_TOKEN,
    SLACK_SIGNING_SECRET,
    KNOWLEDGE_BASE_DIR,
    BASE_URL,
    LLM_MAX_TOKENS,
    REPO_PATH,
    REPO_NAME
)

logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s  %(levelname)s  %(message)s"
)
logger = logging.getLogger(__name__)

# FastAPI app
app = FastAPI(title="ARIA Webhook Server")

# Serve report images so Slack/GitHub can see them via ngrok
reports_path = os.path.join(os.getcwd(), "reports")
os.makedirs(reports_path, exist_ok=True)
app.mount("/reports", StaticFiles(directory=reports_path), name="reports")

# Slack Bolt app
slack_app = App(
    token          = SLACK_BOT_TOKEN,
    signing_secret = SLACK_SIGNING_SECRET
)
slack_handler = SlackRequestHandler(slack_app)


# ════════════════════════════════════════════════════════════════
#  GITHUB WEBHOOK — listens for PR events
# ════════════════════════════════════════════════════════════════

def verify_github_signature(payload: bytes, signature: str) -> bool:
    """Verify the webhook is really from GitHub."""
    if not GITHUB_WEBHOOK_SECRET:
        return True
    expected = "sha256=" + hmac.new(
        GITHUB_WEBHOOK_SECRET.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


async def handle_pr_opened(repo_name: str, pr_number: int):
    """Background task: review PR autonomously when it opens."""
    try:
        logger.info(f"🤖 ARIA auto-triggered: PR #{pr_number} opened in {repo_name}")
        from aria_graph import run_pr_review_workflow
        run_pr_review_workflow(repo_name=repo_name, pr_number=pr_number, repo_path=REPO_PATH)
        logger.info(f"✅ PR #{pr_number} reviewed automatically")
    except Exception as e:
        logger.error(f"PR review error: {e}")


async def handle_push(repo_name: str, commits_count: int):
    """Background task: re-scan if significant push."""
    if commits_count >= 5:
        logger.info(f"📥 Large push detected: {commits_count} commits in {repo_name}")


async def handle_issue_comment(repo_name: str, pr_number: int, comment_body: str, author: str):
    """Background task: respond to PR comments using Q&A Agent."""
    try:
        # Only respond if ARIA is mentioned OR it's a direct question
        mention = "ARIA" in comment_body.upper()
        question = "?" in comment_body
        
        if not (mention or question):
            return

        logger.info(f"🤖 ARIA responding to comment in {repo_name} PR #{pr_number}")
        
        from agents.qa_agent import answer_question
        from agents.pr_guardian_agent import post_github_pr_comment
        from memory.knowledge_base import KnowledgeBase
        # REPO_PATH is already imported from config.settings at the top
        
        # ── Step 1: Fetch Specific Context for THIS PR ──
        kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)
        pr_results = kb.search(f"PR #{pr_number}", "pr_history", n_results=1)
        
        additional_context = f"--- CURRENT CONTEXT: PR #{pr_number} ---\n"
        if pr_results:
            additional_context += f"Last Analysis for this PR:\n{pr_results[0]['content']}\n"
        else:
            additional_context += "No previous analysis found for this specific PR yet.\n"
        additional_context += "------------------------------------------\n"

        # ── Step 2: Clean Question and Answer ──
        clean_question = comment_body.replace("ARIA", "").replace("@ARIA", "").strip()
        from agents.qa_agent import answer_question
        response = answer_question(clean_question, author, additional_context=additional_context, repo_path=REPO_PATH)
        
        # ── Step 3: Post the response ──
        full_reply = f"👋 Hey @{author}!\n\n{response}"
        post_github_pr_comment(repo_name, pr_number, full_reply)
        
        logger.info(f"✅ Comment response posted to PR #{pr_number}")
    except Exception as e:
        logger.error(f"Error handling issue comment: {e}")


def handle_suggestion_accepted(repo_name: str, pr_number: int, comment: dict):
    """
    Background task: when ARIA's suggestion is accepted (committed),
    log the fix in the knowledge base and send a Slack confirmation.
    """
    try:
        from memory.knowledge_base import KnowledgeBase
        from config.settings import KNOWLEDGE_BASE_DIR, SLACK_WEBHOOK_URL
        from slack_sdk.webhook import WebhookClient

        file_path  = comment.get("path", "unknown")
        body       = comment.get("body", "")
        author     = comment.get("user", {}).get("login", "unknown")

        logger.info(f"✅ Suggestion accepted in PR #{pr_number}: {file_path} by {author}")
        print(f"\n[ARIA] ACCEPTED SUGGESTION in PR #{pr_number} by {author}\n")

        # Store in knowledge base
        kb = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)
        kb.store_file(
            file_path   = f"fix_accepted:PR#{pr_number}:{file_path}",
            content     = body,
            description = f"Fix accepted by {author} in PR #{pr_number} for {file_path}",
            module      = "accepted_fixes"
        )

        # Slack notification
        client = WebhookClient(SLACK_WEBHOOK_URL)
        client.send(text=(
            f"✅ *Fix Applied!*\n"
            f"PR #{pr_number} in `{repo_name}`\n"
            f"File: `{file_path}`\n"
            f"Accepted by: {author}\n"
            f"_ARIA's suggestion was committed to the codebase._"
        ))

    except Exception as e:
        logger.error(f"Error tracking suggestion: {e}")


@app.post("/webhook/github")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    GitHub sends events here automatically.
    ARIA wakes up and acts without any human trigger.
    """
    payload   = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")
    event     = request.headers.get("X-GitHub-Event", "")

    # Verify it is really GitHub
    if not verify_github_signature(payload, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    data = await request.json()

    # PR opened or reopened → auto review
    if event == "pull_request" and data.get("action") in ["opened", "reopened", "synchronize"]:
        repo_name = data["repository"]["full_name"]
        pr_number = data["pull_request"]["number"]
        logger.info(f"📥 GitHub event: PR #{pr_number} {data['action']} in {repo_name}")
        print(f"\n[ARIA] RECEIVED PR EVENT: #{pr_number} {data['action']}\n")
        background_tasks.add_task(handle_pr_opened, repo_name, pr_number)
        return JSONResponse({"status": "PR review started", "pr": pr_number})

    # Review comment action → track suggestion acceptance
    if event == "pull_request_review_comment" and data.get("action") == "created":
        comment = data.get("comment", {})
        # Check if this is a commit from an accepted suggestion
        if comment.get("commit_id"):
            background_tasks.add_task(
                handle_suggestion_accepted,
                data["repository"]["full_name"],
                data.get("pull_request", {}).get("number", 0),
                comment
            )
            return JSONResponse({"status": "suggestion tracked"})

    # Push → check if significant
    if event == "push":
        repo_name     = data["repository"]["full_name"]
        commits_count = len(data.get("commits", []))
        background_tasks.add_task(handle_push, repo_name, commits_count)
        return JSONResponse({"status": "push received", "commits": commits_count})

    # Issue comment → Q&A or command
    if event == "issue_comment" and data.get("action") == "created":
        repo_name = data["repository"]["full_name"]
        pr_number = data["issue"]["number"]
        comment   = data.get("comment", {})
        author    = comment.get("user", {}).get("login", "unknown")
        body      = comment.get("body", "")
        
        # Check if it's a pull request comment (not just an issue)
        if "pull_request" in data["issue"]:
            logger.info(f"📥 GitHub event: Comment on PR #{pr_number} by {author}")
            print(f"\n[ARIA] RECEIVED PR COMMENT by {author}: {body[:50]}...\n")
            background_tasks.add_task(handle_issue_comment, repo_name, pr_number, body, author)
            return JSONResponse({"status": "processing comment"})

    print(f"\n[ARIA] RECEIVED GITHUB EVENT: {event}\n")
    return JSONResponse({"status": "event received", "event": event})


# ════════════════════════════════════════════════════════════════
#  SLACK EVENT LISTENER — listens for @ARIA mentions
# ════════════════════════════════════════════════════════════════

@slack_app.event("app_mention")
def handle_aria_mention(event, say, client):
    """
    Developer types @ARIA in Slack.
    ARIA answers automatically using Agentic RAG.
    ZERO human intervention needed.
    """
    question      = event.get("text", "")
    user_id       = event.get("user", "")
    developer_name = "Developer"

    # Clean the @ARIA mention from the question
    question = question.replace(f"<@{event.get('bot_id', '')}> ", "").strip()
    # Remove any user mention tags
    import re
    question = re.sub(r"<@[A-Z0-9]+>", "", question).strip()

    logger.info(f"📥 Slack mention from {user_id}: {question}")

    # Get developer name from Slack
    try:
        user_info      = client.users_info(user=user_id)
        developer_name = user_info["user"]["real_name"]
    except Exception:
        pass

    # Answer using Agentic RAG
    try:
        from agents.qa_agent import answer_question
        answer = answer_question(question, developer_name, repo_path=REPO_PATH)
        say(f"👋 Hey {developer_name}!\n\n{answer}")
        logger.info(f"✅ Answered {developer_name}'s question automatically")
    except Exception as e:
        logger.error(f"Q&A error: {e}")
        say(f"Sorry {developer_name}, I had trouble finding that. Try asking more specifically.")


@slack_app.event("member_joined_channel")
def handle_member_joined(event, client):
    """
    New member joins a channel.
    ARIA automatically starts onboarding.
    """
    user_id = event.get("user", "")
    logger.info(f"📥 New member joined: {user_id}")

    try:
        user_info      = client.users_info(user=user_id)
        developer_name = user_info["user"]["real_name"]

        # Post welcome message
        client.chat_postMessage(
            channel = event["channel"],
            text    = f"👋 Welcome {developer_name}! I'm ARIA — your codebase intelligence assistant.\n\nI'm scanning the codebase and will send you a personalised onboarding plan shortly.\n\nYou can ask me anything anytime by typing `@ARIA` followed by your question!"
        )

        # Trigger ARIA Onboarding Agent in background
        from aria_graph import run_onboarding_workflow
        from config.settings import REPO_PATH, REPO_NAME
        
        # Use threading because background_tasks is not in scope here
        onboarding_thread = threading.Thread(
            target=run_onboarding_workflow,
            args=(developer_name, user_id, REPO_PATH, REPO_NAME)
        )
        onboarding_thread.start()

        logger.info(f"✅ Welcomed and started onboarding for {developer_name}")

    except Exception as e:
        logger.error(f"Member joined error: {e}")


@slack_app.event("message")
def handle_message(event, logger):
    """Catch all other messages — ignore them silently."""
    pass


# ════════════════════════════════════════════════════════════════
#  SLACK ROUTES
# ════════════════════════════════════════════════════════════════

@app.post("/slack/events")
async def slack_events(request: Request):
    """Slack sends all events here."""
    return await slack_handler.handle(request)


@app.post("/slack/actions")
async def slack_actions(request: Request):
    """Slack sends button clicks and interactions here."""
    return await slack_handler.handle(request)


# ════════════════════════════════════════════════════════════════
#  HEALTH CHECK
# ════════════════════════════════════════════════════════════════

@app.get("/health")
async def health():
    return {
        "status":  "ARIA is running",
        "version": "v2",
        "endpoints": {
            "github_webhook": "/webhook/github",
            "slack_events":   "/slack/events",
        }
    }


@app.get("/")
async def root():
    return {"message": "ARIA v2 — Autonomous Repository Intelligence Agent", "status": "running"}


# ════════════════════════════════════════════════════════════════
#  RUN
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    logger.info("🚀 ARIA Webhook Server starting...")
    logger.info("   GitHub webhooks: POST /webhook/github")
    logger.info("   Slack events:    POST /slack/events")
    logger.info("   Health check:    GET  /health")
    uvicorn.run(app, host="0.0.0.0", port=8000)
