import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

TOKEN = os.environ["GH_TOKEN"]
APP_ENV = os.environ.get("APP_ENV", "production").strip().lower()
IS_DEV = APP_ENV in {"development", "dev"}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WHITELIST_PATH = os.path.join(SCRIPT_DIR, "whitelist.txt")

PREVIEW_DIR = os.environ.get("PREVIEW_DIR", SCRIPT_DIR).strip() or SCRIPT_DIR
PREVIEW_OUTPUT_PATH = os.path.join(PREVIEW_DIR, "to_unfollow_preview.txt")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "gh-unfollow-bot",
}


def api_request(method: str, url: str):
    req = urllib.request.Request(url, method=method, headers=HEADERS)
    with urllib.request.urlopen(req) as resp:
        body = resp.read().decode("utf-8")
        return (json.loads(body) if body else None), resp.headers


def fetch_all(endpoint: str) -> list[dict]:
    items = []
    page = 1
    while True:
        url = f"https://api.github.com{endpoint}?per_page=100&page={page}"
        data, _ = api_request("GET", url)
        if not data:
            break
        items.extend(data)
        if len(data) < 100:
            break
        page += 1
    return items


def parse_entries(raw_text: str) -> set[str]:
    """Parse comma- and/or newline-separated GitHub usernames (ignoring # comments)."""
    entries = set()
    for line in raw_text.splitlines():
        no_comment = line.split("#", 1)[0]
        for part in no_comment.split(","):
            cleaned = part.strip().lower()
            if cleaned:
                entries.add(cleaned)
    return entries


def ensure_whitelist_file(path: str) -> None:
    """Create a starter whitelist.txt with trailing-comma format if missing locally."""
    if os.path.exists(path):
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Protected GitHub usernames (one per line ending with a comma)\n")
        f.write("# Example:\n")
        f.write("# torvalds,\n")


def load_whitelist(path: str) -> set[str]:
    allowed = set()

    if IS_DEV:
        ensure_whitelist_file(path)

    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            allowed.update(parse_entries(f.read()))

    env_whitelist = os.environ.get("WHITELIST_USERS", "")
    if env_whitelist.strip():
        allowed.update(parse_entries(env_whitelist))

    return allowed


def main():
    whitelist = load_whitelist(WHITELIST_PATH)
    followers = {u["login"].lower() for u in fetch_all("/user/followers")}
    following = fetch_all("/user/following")

    org_count = sum(1 for account in following if account.get("type") == "Organization")

    targets = []
    for account in following:
        login = account["login"]
        login_lower = login.lower()
        account_type = account.get("type", "User")

        if account_type == "Organization":
            continue
        if login_lower in whitelist:
            continue
        if login_lower in followers:
            continue

        targets.append(login)

    if IS_DEV:
        print("Running in mode: DEVELOPMENT (Preview Only)")
        print(f"Current working directory: {os.getcwd()}")
        print(
            f"Followers: {len(followers)} | Following: {len(following)} "
            f"| Orgs: {org_count} | Whitelisted: {len(whitelist)}"
        )

        os.makedirs(PREVIEW_DIR, exist_ok=True)
        abs_output = os.path.abspath(PREVIEW_OUTPUT_PATH)
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        with open(abs_output, "w", encoding="utf-8") as f:
            f.write(
                f"# Generated at {timestamp} | Orgs skipped: {org_count} | Total targets: {len(targets)}\n"
            )
            f.write("# Copy any username line you want to keep directly into .github/scripts/whitelist.txt\n\n")
            for login in targets:
                f.write(f"{login},\n")
                print(f"[DEV] Would unfollow: {login},")

        print(f"\nSaved {len(targets)} users to {abs_output}. No accounts were unfollowed.")
        return

    failed_count = 0
    for login in targets:
        try:
            api_request("DELETE", f"https://api.github.com/user/following/{login}")
            time.sleep(0.5)
        except urllib.error.HTTPError:
            failed_count += 1

    if failed_count > 0:
        print("Process failed")
        sys.exit(1)

    print("Process success")


if __name__ == "__main__":
    main()