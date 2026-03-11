import os
import requests
import json
from dotenv import load_dotenv

load_dotenv(r"c:\2026 sem 6\aria\.env")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
REPO = "Niraksha/FinanceHub"
PR_NUMBER = 4

url = f"https://api.github.com/repos/{REPO}/pulls/{PR_NUMBER}/reviews"
headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

response = requests.get(url, headers=headers)
if response.status_code == 200:
    with open(r"c:\2026 sem 6\aria\scripts\full_review.txt", "w", encoding="utf-8") as f:
        f.write(json.dumps(response.json(), indent=2))
    print("✅ Full review written to scripts/full_review.txt")
else:
    print(f"❌ Error: {response.status_code}")
