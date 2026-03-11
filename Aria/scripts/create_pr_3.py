import os
import requests
from dotenv import load_dotenv

load_dotenv(r"c:\2026 sem 6\aria\.env")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
REPO = "Niraksha/FinanceHub"
BRANCH = "feature/visual-verify-3"
BASE = "main"

url = f"https://api.github.com/repos/{REPO}/pulls"
headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}
data = {
    "title": "feat: Visual Verification PR #3 (Security & Blast Radius)",
    "body": "This PR is for verifying the final ARIA visual and notification systems.\n\n### Changes:\n- Added shell execution vulnerability in `validators.py`\n- Validated PR Guardian, Slack WebClient, and Blast Radius generation.\n\n@ARIA, analyze this and show me the visuals!",
    "head": BRANCH,
    "base": BASE
}

print(f"🚀 Creating PR #3 for {REPO}...")
response = requests.post(url, json=data, headers=headers)

if response.status_code == 201:
    pr_data = response.json()
    print(f"✅ PR #3 Created Successfully!")
    print(f"🔗 PR URL: {pr_data['html_url']}")
    print(f"🔢 PR Number: {pr_data['number']}")
else:
    print(f"❌ Failed to create PR: {response.status_code}")
    print(response.text)
