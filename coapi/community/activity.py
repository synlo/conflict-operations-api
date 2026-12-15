"""Public event formatting. Never relay arbitrary commit text or user-provided URLs."""
import hashlib
import hmac
import json
import re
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


def positive(value):
    if type(value) is int and 0 < value < 10**16:
        return value
    return None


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
        count = positive(p.get("distinct_size")) or positive(p.get("size"))
        label = "New code landed on the main branch."
        if count:
            label = "One change landed on the main branch." if count == 1 else f"{count} changes landed on the main branch."
    elif kind == "WorkflowRun":
        run = positive(p.get("id"))
        if not run:
            return None
        path = "/actions/runs/" + str(run)
        index, attempt = positive(p.get("run_number")), positive(p.get("run_attempt"))
        title = "Run #" + str(index) if index else "The project checks"
        if attempt and attempt > 1:
            title += f" (attempt {attempt})"
        result = {"success": "passed.", "failure": "failed. Open the run for details.",
                  "cancelled": "was cancelled." if index else "were cancelled.",
                  "timed_out": "ran out of time.", "skipped": "skipped."}
        label = title + " " + result.get(p.get("conclusion"), "finished.")
    elif kind == "ReleaseEvent":
        if act != "published" or p.get("release", {}).get("draft"):
            return None
        release = p.get("release", {})
        tag = release.get("tag_name", "")
        path, label = "/releases", "Read the change list and upgrade instructions."
        if re.fullmatch(r"v?[0-9]+(?:[.][0-9]+){1,3}(?:-[a-z0-9.-]+)?", tag) and len(tag) <= 40:
            path = "/releases/tag/" + tag
            label = f"{tag} is available " + ("as a preview." if release.get("prerelease") else "now.")
    else:
        pr = kind == "PullRequestEvent"
        obj = p.get("pull_request" if pr else "issue", {})
        if act not in ("opened", "closed", "reopened", "merged"):
            return None
        if pr and obj.get("merged"):
            act = "merged"
        n = positive(obj.get("number", p.get("number")))
        if not n:
            return None
        verbs = ({"opened": "is ready for review", "merged": "was merged", "closed": "closed without merging",
                  "reopened": "is open for review again"} if pr else
                 {"opened": "was reported", "closed": "was closed", "reopened": "was reopened"})
        if act not in verbs:
            return None
        label = f"#{n} {verbs[act]}."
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
    # The events API can lag behind releases. Use the same delivery key on both paths.
    for release in get("/releases?per_page=10"):
        if release.get("draft") is not False or not release.get("published_at"):
            continue
        events.append(dict(type="ReleaseEvent", id=f"release-{release['id']}",
                           created_at=release["published_at"], public=True, repo=dict(id=number, name=repo),
                           payload=dict(action="published", release=release)))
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
    queue, seen = [], set()
    for event in events:
        if event["created_at"] < since:
            continue
        text = render(event, repo, number)
        if not text:
            continue
        uid = str(event["id"])
        if event["type"] == "ReleaseEvent":
            release = event["payload"].get("release", {})
            if release.get("id") is not None:
                uid = f"release-{int(release['id'])}"
        if uid in seen or db.execute("SELECT 1 FROM activity WHERE source=? AND event=?", (number, uid)).fetchone():
            continue
        seen.add(uid)
        queue.append((uid, event["type"], text))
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
