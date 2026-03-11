
import sys
import os

# Add parent directory to path
sys.path.append(os.getcwd())

from aria_graph import run_onboarding_workflow
from config.settings import REPO_PATH, REPO_NAME

def main():
    print("🎓 Manual Onboarding Trigger")
    print("-" * 30)
    
    # You can change this name to see it reflected in Slack!
    dev_name = input("Enter developer name to onboard [Default: Niraksha]: ") or "Niraksha"
    slack_id = "U12345678" # Dummy Slack ID
    
    print(f"\n🚀 Starting autonomous onboarding for {dev_name}...")
    print(f"📂 Repo: {REPO_NAME}")
    print(f"📍 Path: {REPO_PATH}")
    
    try:
        run_onboarding_workflow(
            developer_name=dev_name,
            developer_slack_id=slack_id,
            repo_path=REPO_PATH,
            repo_name=REPO_NAME
        )
        print("\n✅ Onboarding workflow completed successfully!")
        print("Check your Slack channel for the rich onboarding plan.")
    except Exception as e:
        print(f"\n❌ Onboarding failed: {e}")

if __name__ == "__main__":
    main()
