"""Step 1: collect projects on four roads, because each one shows what the others miss.

popular   repository search, most stars first
newest    the same search, last change first
lists     links inside the curated lists ("awesome ...") that the first two roads found
files     code search, for projects whose name and description say nothing useful
"""

import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from gh_deepfind import github
from gh_deepfind.hunt import Hunt, Job

ALIVE_DAYS = 365  # a project without a change for longer is left out
MAX_LISTS = 10
LINKS_PER_LINE = 2  # the first links of a line name the project; later ones are extras
SEARCH_PAUSE = 2.2  # GitHub allows 30 searches a minute
CODE_SEARCH_PAUSE = 7  # and 10 code searches
CURATED = re.compile(r"awesome|curated|collection", re.I)
LINK = re.compile(r"github\.com/([\w.-]+/[\w.-]+)")
COMMON_WORDS = {"topic", "tool", "tools", "agent", "code", "open", "source", "python"}


def search(job: Job, hunt: Hunt, max_links: int = 260) -> str:
    since = (date.today() - timedelta(days=ALIVE_DAYS)).isoformat()
    _popular_and_newest(job, hunt, since)
    named = _inside_files(job)
    lists = _curated_lists(hunt)
    for name in lists:
        for link in links_about(github.front_page(name), topic_words(job.queries)):
            named[link].append(f"list: {name}")
    _look_up(named, hunt, since, max_links)
    little_known = sum(p["stars"] < 20 for p in hunt.projects.values())
    return (
        f"{len(hunt.projects)} projects found, {little_known} of them with under 20 stars; "
        f"{len(lists)} curated lists read"
    )


def _popular_and_newest(job: Job, hunt: Hunt, since: str) -> None:
    for query in job.queries:
        for road, sort in (("popular", "stars"), ("newest", "updated")):
            for item in github.search_projects(f"{query} pushed:>{since}", sort):
                add(hunt, item, f"{road}: {query}")
            time.sleep(SEARCH_PAUSE)


def _inside_files(job: Job) -> dict[str, list[str]]:
    named = defaultdict(list)
    for query in job.code:
        for name in dict.fromkeys(github.search_code(query)):
            named[name].append(f"file: {query}")
        time.sleep(CODE_SEARCH_PAUSE)
    return named


def _curated_lists(hunt: Hunt) -> list[str]:
    lists = [n for n, p in hunt.projects.items() if CURATED.search(f"{n} {p['about']}")]
    return sorted(lists, key=lambda n: -hunt.projects[n]["stars"])[:MAX_LISTS]


def _look_up(named: dict[str, list[str]], hunt: Hunt, since: str, limit: int) -> None:
    """Fetch the facts of projects that so far are only a name."""
    unknown = [name for name in named if name not in hunt.projects][:limit]
    with ThreadPoolExecutor(6) as pool:
        for name, item in zip(unknown, pool.map(github.project, unknown)):
            if item and not item.get("archived") and (item.get("pushed_at") or "") > since:
                for road in named[name]:
                    add(hunt, item, road)


def add(hunt: Hunt, item: dict, road: str) -> None:
    licence = (item.get("license") or {}).get("spdx_id") or "no licence"
    facts = {
        "stars": item.get("stargazers_count", 0),
        "about": (item.get("description") or "")[:240],
        "changed": (item.get("pushed_at") or "")[:10],
        "licence": "own licence text" if licence == "NOASSERTION" else licence,
        "found_by": [],
    }
    found_by = hunt.projects.setdefault(item["full_name"], facts)["found_by"]
    if road not in found_by:
        found_by.append(road)


def topic_words(queries: list[str]) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", " ".join(queries).lower())) - COMMON_WORDS


def links_about(page: str, words: set[str]) -> list[str]:
    """Projects linked on the lines of a page that mention one of the words."""
    found = []
    for line in page.splitlines():
        if any(word in line.lower() for word in words):
            found += LINK.findall(line)[:LINKS_PER_LINE]
    return list(dict.fromkeys(name.removesuffix(".git").strip(".") for name in found))
