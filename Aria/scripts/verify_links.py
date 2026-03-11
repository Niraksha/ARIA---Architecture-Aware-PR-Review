import os
import requests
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
    reviews = response.json()
    for r in reviews:
        body = r.get("body", "")
        if "reports" in body:
            print("✅ FOUND VISUAL LINKS IN REVIEW:")
            import re
            links = re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', body)
            for link in links:
                if "reports" in link:
                    print(f"🔗 {link}")
else:
    print(f"❌ Error: {response.status_code}")
