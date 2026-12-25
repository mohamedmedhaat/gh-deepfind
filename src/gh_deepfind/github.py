"""Read-only calls to GitHub through the official `gh` command, which holds the sign-in."""

import json
import subprocess
import sys
import time
from urllib.parse import quote

TRIES = 3
RATE_LIMIT_WAIT = 25  # seconds
RAW = ["-H", "Accept: application/vnd.github.raw"]


def get(path: str, raw: bool = False):
    """The answer as JSON (or as text with raw=True); None when GitHub has nothing to give."""
    command = ["gh", "api", path, *(RAW if raw else [])]
    for attempt in range(TRIES):
        done = subprocess.run(command, capture_output=True, text=True, timeout=60)
        if done.returncode == 0:
            return done.stdout if raw else json.loads(done.stdout)
        if "rate limit" not in done.stderr.lower():
            break
        if attempt < TRIES - 1:
            time.sleep(RATE_LIMIT_WAIT)
    if "HTTP 404" not in done.stderr:
        print(f"GitHub did not answer {path[:80]}: {done.stderr.strip()[:120]}", file=sys.stderr)
    return None


def search_projects(query: str, sort: str) -> list[dict]:
    found = get(f"search/repositories?q={quote(query)}&sort={sort}&per_page=60")
    return (found or {}).get("items", [])


def search_code(query: str) -> list[str]:
    """Names of the projects that have a file matching the query."""
    found = get(f"search/code?q={quote(query)}&per_page=60")
    return [item["repository"]["full_name"] for item in (found or {}).get("items", [])]


def project(name: str) -> dict | None:
    return get(f"repos/{name}")


def front_page(name: str) -> str:
    return get(f"repos/{name}/readme", raw=True) or ""


def files(name: str) -> list[tuple[str, int]]:
    """Path and size of every file in the project."""
    tree = get(f"repos/{name}/git/trees/HEAD?recursive=1") or {}
    return [(f["path"], f.get("size", 0)) for f in tree.get("tree", []) if f["type"] == "blob"]
