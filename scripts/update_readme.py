"""Refresh the auto-generated sections of README.md from the GitHub API."""
import html
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

USER = os.environ.get("GH_USER", "21paxon")
TOKEN = os.environ.get("GITHUB_TOKEN")
MAX_REPOS = 6
MAX_ACTIVITY = 6
KIGALI = timezone(timedelta(hours=2))


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(f"https://api.github.com{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def clean(text):
    """Keep free text from breaking the Markdown table."""
    text = " ".join((text or "").split())
    return html.escape(text, quote=False).replace("|", "\\|")


def day(timestamp):
    moment = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return moment.astimezone(KIGALI).strftime("%d %b %Y")


def repo_section(repos):
    own = [r for r in repos
           if not (r["fork"] or r["archived"] or r["private"])
           and r["name"].lower() != USER.lower()]
    own.sort(key=lambda r: r["pushed_at"] or "", reverse=True)
    if not own:
        return "_No public repositories yet._"
    rows = ["| Repository | Description | Language | Stars | Last push |",
            "|---|---|---|---|---|"]
    for r in own[:MAX_REPOS]:
        rows.append(
            f"| [**{r['name']}**]({r['html_url']}) | {clean(r['description']) or '—'} "
            f"| {r['language'] or '—'} | {r['stargazers_count']} | {day(r['pushed_at'])} |")
    return "\n".join(rows)


def describe(event):
    kind, payload = event["type"], event.get("payload", {})
    name = event["repo"]["name"]
    link = f"[{name}](https://github.com/{name})"
    if kind == "PushEvent":
        return f"⬆️ Pushed to {link}"
    if kind == "CreateEvent":
        what = payload.get("ref_type", "item")
        return f"🌱 Created a {what} in {link}"
    if kind == "PullRequestEvent":
        action = payload.get("action", "updated")
        if action == "closed" and payload.get("pull_request", {}).get("merged"):
            action = "merged"
        return f"🔀 {action.capitalize()} a pull request in {link}"
    if kind == "IssuesEvent":
        return f"❗ {payload.get('action', 'updated').capitalize()} an issue in {link}"
    if kind == "ReleaseEvent":
        return f"🚀 Published a release in {link}"
    if kind == "WatchEvent":
        return f"⭐ Starred {link}"
    if kind == "ForkEvent":
        return f"🍴 Forked {link}"
    return None


def activity_section(events):
    lines, seen = [], set()
    for event in events:
        # Skip the profile repo so the bot's own refreshes don't fill the list.
        if event["repo"]["name"].lower() == f"{USER}/{USER}".lower():
            continue
        text = describe(event)
        if not text:
            continue
        line = f"- {text} · {day(event['created_at'])}"
        if line not in seen:
            seen.add(line)
            lines.append(line)
        if len(lines) == MAX_ACTIVITY:
            break
    return "\n".join(lines) or "_No recent public activity._"


def replace(readme, name, body, inline=False):
    start, end = f"<!--START_SECTION:{name}-->", f"<!--END_SECTION:{name}-->"
    pattern = re.compile(re.escape(start) + ".*?" + re.escape(end), re.S)
    gap = "" if inline else "\n"
    result, count = pattern.subn(lambda _: f"{start}{gap}{body}{gap}{end}", readme)
    if count != 1:
        raise SystemExit(f"Expected one '{name}' section in README.md, found {count}")
    return result


def main():
    repos, page = [], 1
    while True:
        batch = api(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    events = api(f"/users/{USER}/events/public?per_page=100")

    with open("README.md", encoding="utf-8") as file:
        readme = file.read()
    readme = replace(readme, "repos", repo_section(repos))
    readme = replace(readme, "activity", activity_section(events))
    now = datetime.now(KIGALI).strftime("%d %b %Y, %H:%M (Kigali)")
    readme = replace(readme, "updated", now, inline=True)
    with open("README.md", "w", encoding="utf-8") as file:
        file.write(readme)


if __name__ == "__main__":
    main()
