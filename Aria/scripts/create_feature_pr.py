import os
import requests
from dotenv import load_dotenv

# Load ENV from the ARIA project root
load_dotenv(r"c:\2026 sem 6\aria\.env")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
REPO = "Niraksha/FinanceHub"
BRANCH = "feature/security-update"
BASE = "main"

url = f"https://api.github.com/repos/{REPO}/pulls"
headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}
data = {
    "title": "feat: Enhanced Input Validation and Flexible Checkers",
    "body": "This PR adds a more flexible input validation system to FinanceHub.\n\n### Changes:\n- Added `validate_input_unsecure` to `app/utils/validators.py`\n- Integrated validation check into the main application logic in `main.py`\n- Refined existing utility functions.\n\n@ARIA, please review the security implications and architectural blast radius of these changes!",
    "head": BRANCH,
    "base": BASE
}

print(f"🚀 Creating PR for {REPO}...")
response = requests.post(url, json=data, headers=headers)

if response.status_code == 201:
    pr_data = response.json()
    print(f"✅ PR Created Successfully!")
    print(f"🔗 PR URL: {pr_data['html_url']}")
    print(f"🔢 PR Number: {pr_data['number']}")
else:
    print(f"❌ Failed to create PR: {response.status_code}")
    print(response.text)
