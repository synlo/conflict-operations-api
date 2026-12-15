"""Public event formatting. Never relay arbitrary commit text or user-provided URLs."""
import asyncio
import hashlib
import hmac
import json
import re
import sqlite3
from urllib.request import Request, urlopen

KINDS = {
    "PushEvent": "New changes",
    "PullRequestEvent": "Pull request",
    "IssuesEvent": "Issue",
    "ReleaseEvent": "New release",
    "WorkflowRun": "Automated checks",
}
LABELS = {"closed": "closed", "opened": "opened", "reopened": "reopened",
          "merged": "merged", "published": "published", "success": "passed",
          "failure": "failed", "cancelled": "cancelled", "completed": "finished"}


def verified(body, signature, secret, repo, number):
    if len(body) > 4_000_000 or len(secret) < 32:
        raise ValueError("SIZE_OR_KEY")
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("SIGNATURE")
    payload = json.loads(body)
    validate(payload["repository"], repo, number)
    return payload


def validate(meta, repo, number):
    if (not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or meta["id"] != number
            or meta.get("visibility") != "public" or meta.get("private") is not False
            or meta.get("full_name") != repo or meta.get("archived") is not False):
        raise ValueError("SOURCE_MISMATCH")


def render(event, repo, number):
    if event.get("public") is not True or event["repo"]["id"] != number or event["repo"]["name"] != repo:
        raise ValueError("EVENT_MISMATCH")
    kind = event["type"]
    if kind not in KINDS:
        return None
    p = event["payload"]
    act = p.get("action")
    if kind == "PushEvent":
        if p.get("ref") != "refs/heads/main":
            return None
        sha = p.get("head", "")
        path = "/commit/" + sha if re.fullmatch("[a-f0-9]{40}", sha) else "/commits/main"
        label = "The main branch has been updated."
    elif kind == "WorkflowRun":
        path = "/actions/runs/" + str(int(p["id"]))
        label = "The project checks " + LABELS.get(p.get("conclusion"), "finished") + "."
    elif kind == "ReleaseEvent":
        if act != "published" or p.get("release", {}).get("draft"):
            return None
        path, label = "/releases", "Read the change list and upgrade instructions."
    else:
        pr = kind == "PullRequestEvent"
        obj = p.get("pull_request" if pr else "issue", {})
        if act not in ("opened", "closed", "reopened", "merged"):
            return None
        if pr and obj.get("merged"):
            act = "merged"
        n = int(obj.get("number") or p["number"])
        label = f"#{n} was {LABELS[act]}."
        path = ("/pull/" if pr else "/issues/") + str(n)
    return f"**{KINDS[kind]}** · {label} [View on GitHub](<https://github.com/{repo}{path}>)"


def snapshot(repo, number):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("SLUG")
    def get(tail):
        url = "https://api.github.com/repos/" + repo + tail
        with urlopen(Request(url, headers={"User-Agent": "CO-Community/1.0"}), timeout=8) as r:
            if r.geturl() != url:
                raise ValueError("SOURCE_MOVED")
            return json.loads(r.read(5000000))
    validate(get(""), repo, number)
    events = get("/events?per_page=60")
    for job in get("/actions/runs?status=completed&per_page=30")["workflow_runs"]:
        if job.get("repository", {}).get("id") != number or job["repository"].get("private") is not False:
            continue
        events.append(dict(type="WorkflowRun", id=f"job-{job['id']}-{job['run_attempt']}",
                           created_at=job["updated_at"], public=True, repo=dict(id=number, name=repo),
                           payload=job))
    validate(get(""), repo, number)
    return sorted(events, key=lambda e: e["created_at"])


async def deliver(db, events, repo, number, send, since):
    """Reserve delivery before external I/O. Hold uncertain sends for reconciliation."""
    db.execute("CREATE TABLE IF NOT EXISTS activity(source INTEGER,event TEXT,state TEXT,PRIMARY KEY(source,event))")
    queue = []
    for event in events:
        if event["created_at"] < since:
            continue
        text = render(event, repo, number)
        if not text or db.execute("SELECT 1 FROM activity WHERE source=? AND event=?", (number, event["id"])).fetchone():
            continue
        queue.append((event["id"], event["type"], text))
    for key in ("releases", "github-activity"):
        batch = [x for x in queue if (x[1] == "ReleaseEvent") == (key == "releases")]
        for offset in range(0, len(batch), 5):
            group = batch[offset:offset + 5]
            with db:
                db.executemany("INSERT INTO activity VALUES(?,?,'reserved')", [(number,x[0]) for x in group])
            await send(key, "\n".join(dict.fromkeys(x[2] for x in group)))
            with db:
                db.executemany("UPDATE activity SET state='delivered' WHERE source=? AND event=?",
                               [(number,x[0]) for x in group])
