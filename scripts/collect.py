"""Collect daily repository observations with a rolling no-repeat window."""
import json
import os
import re
import time
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1] / "data"
TOPICS = ["llm", "ai-agents", "rag", "machine-learning", "generative-ai", "computer-vision"]
PAGES_PER_TOPIC = 10  # GitHub Search API allows up to 1,000 results per query
NO_REPEAT_DAYS = 7
DUPLICATE_DESCRIPTION_THRESHOLD = 0.88


def api(path, body=None):
    headers = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
               "User-Agent": "RepoPulse-AI", "Accept": "application/vnd.github+json"}
    request = Request("https://api.github.com/" + path, headers=headers,
                      data=json.dumps(body).encode() if body else None)
    for attempt in range(4):
        try:
            with urlopen(request, timeout=60) as response:
                result = json.load(response)
            if isinstance(result, dict) and result.get("errors"):
                raise RuntimeError(result["errors"])
            return result
        except HTTPError as error:
            if attempt == 3 or error.code not in (403, 429, 500, 502, 503, 504):
                raise
            delay = int(error.headers.get("Retry-After", 2 ** (attempt + 1)))
            if error.headers.get("X-RateLimit-Remaining") == "0":
                delay = max(delay, int(error.headers["X-RateLimit-Reset"]) - int(time.time()) + 1)
            if delay > 120:
                raise
            time.sleep(delay)


def _identity_sets(editions):
    ids, names = set(), set()
    for edition in editions:
        for repo in edition:
            if repo.get("id") is not None:
                ids.add(repo["id"])
            name = repo.get("name") or repo.get("full_name")
            if name:
                names.add(name.casefold())
    return ids, names


def _normalized_text(value):
    return " ".join(re.findall(r"[a-z0-9]+", (value or "").casefold()))


def _same_project(left, right):
    """Detect copies with the same repository slug and substantially matching descriptions."""
    left_slug = _normalized_text(left.get("name", "").split("/")[-1])
    right_slug = _normalized_text(right.get("name", "").split("/")[-1])
    if not left_slug or left_slug != right_slug:
        return False
    left_description = _normalized_text(left.get("description"))
    right_description = _normalized_text(right.get("description"))
    if not left_description or not right_description:
        return left_description == right_description
    return SequenceMatcher(None, left_description, right_description).ratio() >= DUPLICATE_DESCRIPTION_THRESHOLD


def deduplicate_repositories(repositories):
    """Keep one strongest representative for each apparent cross-owner project clone."""
    selected = []
    # Strongest candidates are considered first, so a weaker clone cannot displace them.
    ranked = sorted(
        repositories,
        key=lambda repo: (
            -repo.get("stars", 0),
            -repo.get("forks", 0),
            -repo.get("watchers", 0),
            repo.get("pushed_at", ""),
            repo.get("id", 0),
        ),
        reverse=False,
    )
    for repo in ranked:
        if not any(_same_project(repo, kept) for kept in selected):
            selected.append(repo)
    return selected


def discover(day, previous=(), recent_editions=()):
    """Return up to 20 unique projects, excluding previous picks and recent editions."""
    excluded_ids, excluded_names = _identity_sets([previous, *recent_editions])
    start = day - timedelta(days=29)
    repos = {}

    for topic in TOPICS:
        query = f"topic:{topic} is:public fork:false archived:false stars:>0 created:{start}..{day}"
        for page in range(1, PAGES_PER_TOPIC + 1):
            params = {"q": query, "sort": "stars", "order": "desc", "per_page": 100, "page": page}
            result = api("search/repositories?" + urlencode(params))
            if result["incomplete_results"]:
                raise RuntimeError(f"Incomplete GitHub search for {topic} (page {page})")
            items = result.get("items", [])
            if not items:
                break
            for item in items:
                full_name = item["full_name"]
                if item["id"] in excluded_ids or full_name.casefold() in excluded_names:
                    continue
                created = item["created_at"][:10]
                if start.isoformat() <= created <= day.isoformat():
                    repos.setdefault(item["id"], dict(
                        id=item["id"], name=full_name, url=item["html_url"],
                        description=item["description"] or "", created=created,
                        stars=item["stargazers_count"], forks=item.get("forks_count", 0),
                        watchers=item.get("watchers_count", 0),
                        pushed_at=item.get("pushed_at", ""), category=topic,
                    ))
            if len(items) < 100:
                break

    unique = deduplicate_repositories(repos.values())
    ranked = sorted(unique, key=lambda repo: (-repo["stars"], -repo["forks"], repo["id"]))
    # Keep the published schema compact; quality signals are used only for selection.
    for repo in ranked:
        repo.pop("forks", None)
        repo.pop("watchers", None)
        repo.pop("pushed_at", None)
    return ranked[:20]


def main():
    now = datetime.now(timezone.utc)
    day = now.date()
    path = ROOT / "editions" / f"{day}.json"
    if path.exists():
        existing = json.loads(path.read_text())
        if len(existing.get("repos", [])) >= 20:
            return
        # Repair an under-filled edition after deduplication by searching a deeper candidate pool.

    edition_files = sorted(
        p for p in path.parent.glob("*.json")
        if str(day - timedelta(days=NO_REPEAT_DAYS)) <= p.stem < str(day)
    )
    recent_editions = [json.loads(p.read_text())["repos"] for p in edition_files]
    repos = discover(day, recent_editions=recent_editions)
    if not repos:
        raise RuntimeError("No eligible repositories found after applying the 7-day no-repeat window")

    edition = dict(fresh_picks=True, date=str(day), observed=now.isoformat(),
                   start=str(day - timedelta(days=29)), no_repeat_days=NO_REPEAT_DAYS, repos=repos)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(edition, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


if __name__ == "__main__":
    main()
