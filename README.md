# ARIA---Architecture-Aware-PR-Review
ARIA is a multi-agent AI system that analyzes repositories, automates developer onboarding, and performs intelligent pull request reviews using LangGraph, Groq, and ChromaDB.

ARIA — Autonomous Repository Intelligence Agent

**Your 24/7 AI Technical Lead — onboarding, reviewing, and answering autonomously.**

ARIA is a **multi-agent AI system** that provides deep repository intelligence, automated developer onboarding, and proactive pull-request reviews.
Built with **LangGraph, Groq, and ChromaDB**, ARIA understands your repository’s architecture and gives a visualization of it, identifies risks, and helps developers navigate complex codebases.

Instead of manually explaining project structure to every new developer, ARIA automatically **scans, analyzes, and documents your repository**.

# Overview

Modern repositories grow quickly and become difficult to understand. Developers often spend hours figuring out:

* How modules interact
* Where specific logic lives
* What impact a change will cause
* Whether a PR introduces security risks

ARIA solves this by acting as a **repository intelligence layer**.

It continuously analyzes your codebase and provides:

* Automated onboarding guidance
* Context-aware answers to developer questions
* Pull request analysis
* Architectural dependency visualization

ARIA integrates directly with **Slack and GitHub**, allowing developers to interact with the system in their normal workflow.

# Core Features

## Autonomous Developer Onboarding

When a new developer joins the project Slack channel, ARIA automatically:

* Scans the repository
* Identifies the technology stack
* Maps key modules and dependencies
* Generates a **personalized onboarding guide**
* Suggests **first tasks for the developer**

This eliminates the need for manual walkthroughs.

## Agentic Codebase Q&A

Developers can ask questions about the codebase directly from:

* Slack
* GitHub PR comments
* CLI interface

ARIA uses **Retrieval-Augmented Generation (RAG)** to search the project's knowledge base stored in **ChromaDB**.

Example questions:

* "How does the authentication system work?"
* "Where is the API rate limiter implemented?"
* "Which services depend on the payment module?"

ARIA responds with **context-aware answers and source references**.

## PR Agent

When a Pull Request is opened, ARIA automatically performs a multi-layer review.

It analyzes the PR and provides:

* Logic issue detection
* Security risk detection
* Architectural blast radius analysis
* Dependency mapping
* Dead code identification
* Documentation gap detection

This acts as an **AI-powered technical reviewer**.

## Architectural Blast Radius

ARIA calculates the **impact scope of a code change**.

It determines:

* Which modules depend on the changed files
* What services may break
* How deeply the change propagates through the system

This helps developers understand **risk before merging code**.


## Smart Visualization

ARIA generates visual diagrams showing:

* Module dependencies
* Service interactions
* Impact of code changes

These visualizations help teams:

* Plan refactors
* Understand architecture faster
* Identify tightly coupled components

# System Architecture

ARIA is built using a **multi-agent architecture** orchestrated by LangGraph.

Each agent has a specialized responsibility.

| Agent          | Responsibility                              |
| -------------- | ------------------------------------------- |
| Scanner Agent  | Scans and indexes repository structure      |
| QA Agent       | Handles developer queries using RAG         |
| PR Agent       | Reviews pull requests and calculates impact |
| Reporter Agent | Generates reports and visualizations        |

All agents share a centralized **knowledge base powered by ChromaDB**.

# Tech Stack

| Layer           | Technology | Purpose                             |
| --------------- | ---------- | ----------------------------------- |
| Orchestration   | LangGraph  | Multi-agent workflow orchestration  |
| LLM Inference   | Groq       | High-speed language model inference |
| Vector Database | ChromaDB   | Semantic search & knowledge storage |
| Web Framework   | FastAPI    | Webhook server for autonomous mode  |
| Integrations    | Slack SDK  | Developer interaction interface     |
| Integrations    | PyGithub   | GitHub API integration              |
| Integrations    | GitPython  | Local repository analysis           |

# Usage

ARIA supports **two execution modes**.

1. CLI Mode
2. Autonomous Mode

---

# CLI Mode

CLI mode allows manual execution of ARIA commands.

---

### Onboard a Developer

```bash
python aria.py onboard \
  --developer "Jane Smith" \
  --slack-id "U12345" \
  --repo-path "./path/to/repo" \
  --repo-name "org/repo"
```

This command generates a **personalized onboarding report**.

---

### Ask a Codebase Question

```bash
python aria.py ask --question "How does the auth token manager work?"
```

ARIA will search the knowledge base and return the relevant answer.

---

### Review a Pull Request

```bash
python aria.py review --repo "org/repo" --pr 42
```

ARIA will perform an automated PR review.

---

# Autonomous Mode

Autonomous mode enables real-time AI workflows.

Start the FastAPI server:

```bash
python webhook_server.py
```

ARIA will now listen for events from **GitHub and Slack**.

---

### Configure Webhooks

| Platform | Event               | Endpoint          |
| -------- | ------------------- | ----------------- |
| GitHub   | Pull Request Opened | `/webhook/github` |
| Slack    | App Mention         | `/webhook/slack`  |
| Slack    | Member Joined       | `/webhook/slack`  |

Example webhook URL:

```
https://your-domain/webhook/github
```

Once enabled, ARIA will:

* Automatically review new pull requests
* Respond to developer questions
* Generate onboarding guides

---

# Project Structure

```
aria/
│
├── aria.py
├── webhook_server.py
├── aria_graph.py
├── requirements.txt
├── .env.example
│
├── agents/
│   ├── scanner_agent.py
│   ├── pr_guardian.py
│   ├── qa_agent.py
│   └── reporter_agent.py
│
├── memory/
│
├── state/
│
├── config/
│
└── scripts/

# Example Workflow

1. A developer joins the Slack workspace
2. ARIA detects the event
3. Scanner agent analyzes the repository
4. Knowledge is stored in ChromaDB
5. ARIA generates onboarding instructions
6. Developer asks questions via Slack
7. QA agent retrieves relevant code context


# Future Improvements

Planned improvements include:

* GitHub Copilot style code suggestions
* IDE plugins for VS Code
* CI/CD integration
* Advanced security auditing

* Demo GIF section
* Badges (build, license, Python version)
* A powerful **project pitch section**

That will make your repo look **like a top AI project**.
