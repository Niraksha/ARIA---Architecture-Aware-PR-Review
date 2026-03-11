"""
aria.py
-------
ARIA — Autonomous Repository Intelligence Agent
Main entry point.

Usage:

  # Onboard a new developer
  python aria.py onboard --developer "Niraksha" --slack-id "U12345" --repo-path "./demo-ecommerce" --repo-name "Niraksha/demo-ecommerce"

  # Ask a question about the codebase
  python aria.py ask --question "Where is the payment logic?" --developer "Niraksha"

  # Review a PR manually
  python aria.py review --repo "Niraksha/demo-ecommerce" --pr 5
"""

import sys
import logging
import argparse

logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s  %(levelname)s  %(message)s",
    datefmt= "%H:%M:%S"
)

logger = logging.getLogger(__name__)


def cmd_onboard(args):
    from aria_graph import run_onboarding_workflow
    logger.info(f"Starting onboarding for {args.developer}...")
    state = run_onboarding_workflow(
        developer_name     = args.developer,
        developer_slack_id = args.slack_id,
        repo_path          = args.repo_path,
        repo_name          = args.repo_name
    )
    print(f"\n✅ Onboarding complete!")
    print(f"   Files scanned:    {state.get('total_files', 0)}")
    print(f"   Modules found:    {len(state.get('modules_found', []))}")
    print(f"   Plan sent to Slack: {state.get('onboarding_complete', False)}")
    print(f"\nSummary:\n{state.get('codebase_summary', '')}")


def cmd_ask(args):
    from aria_graph import run_qa_workflow
    print(f"\n❓ Question: {args.question}")
    print(f"🔍 Searching knowledge base...\n")
    answer = run_qa_workflow(args.question, args.developer)
    print(f"💬 ARIA:\n{answer}\n")


def cmd_review(args):
    from aria_graph import run_pr_review_workflow
    logger.info(f"Reviewing PR #{args.pr} in {args.repo}...")
    state = run_pr_review_workflow(
        repo_name = args.repo,
        pr_number = int(args.pr)
    )
    print(f"\n✅ PR #{args.pr} reviewed!")
    print(f"   Review posted to GitHub and Slack.")


def main():
    parser = argparse.ArgumentParser(description="ARIA — Autonomous Repository Intelligence Agent")
    subparsers = parser.add_subparsers(dest="command")

    # Onboard command
    onboard_parser = subparsers.add_parser("onboard", help="Onboard a new developer")
    onboard_parser.add_argument("--developer",  required=True, help="Developer name")
    onboard_parser.add_argument("--slack-id",   required=True, help="Slack user ID")
    onboard_parser.add_argument("--repo-path",  required=True, help="Local path to the repo")
    onboard_parser.add_argument("--repo-name",  required=True, help="GitHub repo name e.g. org/repo")

    # Ask command
    ask_parser = subparsers.add_parser("ask", help="Ask a question about the codebase")
    ask_parser.add_argument("--question",  required=True, help="Your question")
    ask_parser.add_argument("--developer", default="Developer", help="Your name")

    # Review command
    review_parser = subparsers.add_parser("review", help="Review a Pull Request")
    review_parser.add_argument("--repo", required=True, help="GitHub repo name e.g. org/repo")
    review_parser.add_argument("--pr",   required=True, help="PR number")

    args = parser.parse_args()

    if args.command == "onboard":
        cmd_onboard(args)
    elif args.command == "ask":
        cmd_ask(args)
    elif args.command == "review":
        cmd_review(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
