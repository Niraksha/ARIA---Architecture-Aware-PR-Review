import os
import requests
from dotenv import load_dotenv

load_dotenv(r"c:\2026 sem 6\aria\.env")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
REPO = "Niraksha/FinanceHub"
BRANCH = "feature/visual-verify-4"
BASE = "main"

url = f"https://api.github.com/repos/{REPO}/pulls"
headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}
data = {
    "title": "feat: Visual Verification PR #4 (The Final Test)",
    "body": "Final verification of the repaired ARIA system.\n\n### Changes:\n- Added another small verification change.\n- Testing the fixed syntax and Slack WebClient connectivity.\n\n@ARIA, review this and show the beauty of your visuals!",
    "head": BRANCH,
    "base": BASE
}

print(f"🚀 Creating PR #4 for {REPO}...")
response = requests.post(url, json=data, headers=headers)

if response.status_code == 201:
    pr_data = response.json()
    print(f"✅ PR #4 Created Successfully!")
    print(f"🔗 PR URL: {pr_data['html_url']}")
    print(f"🔢 PR Number: {pr_data['number']}")
else:
    print(f"❌ Failed to create PR: {response.status_code}")
    print(response.text)
