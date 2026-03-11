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

print(f"🔍 Fetching reviews for {REPO} PR #{PR_NUMBER}...")
response = requests.get(url, headers=headers)

if response.status_code == 200:
    reviews = response.json()
    if not reviews:
        print("📭 No reviews found yet.")
    else:
        import sys
        # Force UTF-8 for printing emojis
        sys.stdout.reconfigure(encoding='utf-8')
        print(f"✅ Found {len(reviews)} reviews!")
        for r in reviews:
            print(f"--- Review by {r['user']['login']} ({r['state']}) ---")
            print(r['body'])
            print("-" * 40)
else:
    print(f"❌ Failed to fetch reviews: {response.status_code}")
    print(response.text)
