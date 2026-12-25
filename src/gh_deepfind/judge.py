"""Steps 2 to 4: a language model reads, facts filter, and the model reads again.

sift  the model reads every description against your gap
top   projects with next to nothing in them are dropped by their file list, without a model;
      then the model compares the rest
read  the model opens the front page of the best and scores what is really there
"""

import math
import re
from concurrent.futures import ThreadPoolExecutor
from zlib import crc32

from gh_deepfind import github, prompts
from gh_deepfind.hunt import Hunt, Job
from gh_deepfind.model import ask_until

SIFT_GROUP = 50
TOP_GROUP = 34
GOOD_PICK = 4  # of 5
MIN_FILES = 5
MIN_KB = 25
SHORTEST_ABOUT = 15  # characters; less than that says nothing to judge
FRONT_PAGE_CHARS = 9_000
FILES_SHOWN = 45
WORKERS = 4

CODE = re.compile(
    r"\.(py|js|mjs|ts|tsx|jsx|sh|swift|rs|go|c|cc|cpp|h|java|kt|cs|css|glsl|sql|html"
    r"|svelte|vue|astro|php|rb)$"
)
TEXT = re.compile(r"\.(md|mdx|txt|json|ya?ml)$")
TEST = re.compile(r"(^|/)(tests?|e2e|spec|evals?)/|\.(test|spec)\.|test_")
NOT_THEIRS = re.compile(r"(^|/)(node_modules|dist|build|vendor)/|lock\.|\.min\.")

BULLET = r"^(?:[-*]|\d+[.)])?[ `*]*"
PICK_LINE = re.compile(BULLET + r"([\w.-]+/[\w.-]+)[ `*]*\| *([1-5])\b[^|\n]*\| *(.+)$", re.M)
BEST_LINE = re.compile(BULLET + r"([\w.-]+/[\w.-]+)[ `*]*\| *(.+)$", re.M)
REVIEW_LINE = re.compile(r"^\W*(SCORE|NEW|PROOF|REAL|CATCH|TEST)\W*:\W*(.+)$", re.M)


def sift(job: Job, hunt: Hunt) -> str:
    read = set(hunt.sifted)
    waiting = [
        name
        for name, project in hunt.projects.items()
        if name not in read and len(project["about"]) > SHORTEST_ABOUT
    ]
    # Mixed order: otherwise one group holds all the famous projects and the next only unknown ones.
    waiting.sort(key=lambda name: crc32(name.encode()))
    groups = [waiting[i : i + SIFT_GROUP] for i in range(0, len(waiting), SIFT_GROUP)]

    def ask_about(group: list[str]) -> dict | None:
        rows = "\n".join(f"{name} | {hunt.projects[name]['about'][:150]}" for name in group)
        return ask_until(prompts.sift(job, rows), lambda answer: parse_picks(answer, group))

    with ThreadPoolExecutor(WORKERS) as pool:
        answers = list(pool.map(ask_about, groups))
    for group, picks in zip(groups, answers):
        if picks is not None:  # a group without a pick is read again next time
            hunt.sifted += group
            hunt.picks |= picks
    return (
        f"{len(waiting)} descriptions read in {len(groups)} groups, "
        f"{answers.count(None)} groups without a pick, {len(hunt.picks)} picks"
    )


def parse_picks(answer: str, known) -> dict[str, dict]:
    return {
        name: {"score": int(score), "why": why.strip()[:90]}
        for name, score, why in PICK_LINE.findall(answer)
        if name in known
    }


def file_facts(files: list[tuple[str, int]]) -> dict[str, int]:
    own = [(path, size) for path, size in files if not NOT_THEIRS.search(path)]
    return {
        "files": len(own),
        "code_kb": sum(size for path, size in own if CODE.search(path)) // 1000,
        "text_kb": sum(size for path, size in own if TEXT.search(path)) // 1000,
        "tests": sum(bool(TEST.search(path)) for path, _ in own),
    }


def is_empty(facts: dict[str, int]) -> bool:
    return facts["files"] < MIN_FILES or facts["code_kb"] + facts["text_kb"] < MIN_KB


def top(job: Job, hunt: Hunt, keep: int = 24) -> str:
    picks = [name for name, pick in hunt.picks.items() if pick["score"] >= GOOD_PICK]
    with ThreadPoolExecutor(WORKERS) as pool:
        facts = dict(zip(picks, pool.map(lambda name: file_facts(github.files(name)), picks)))
    full = [name for name in picks if not is_empty(facts[name])]

    def choose(names: list[str], count: int) -> dict[str, str] | None:
        rows = "\n".join(_fact_row(name, hunt.projects[name], facts[name]) for name in names)
        prompt = prompts.top(job, rows, min(count, len(names)))
        return ask_until(prompt, lambda answer: parse_best(answer, names))

    count = math.ceil(len(full) / TOP_GROUP)
    groups = [full[i::count] for i in range(count)]
    # Each group sends more than its share, so that the final still has a choice.
    each = max(6, math.ceil(keep * 1.7 / count)) if count else 0
    with ThreadPoolExecutor(WORKERS) as pool:
        answers = list(pool.map(lambda group: choose(group, each), groups))
    chosen = {name: take for answer in answers if answer for name, take in answer.items()}
    if len(chosen) > keep:
        chosen = choose(list(chosen), keep) or chosen
    hunt.best = dict(list(chosen.items())[:keep])
    return (
        f"{len(picks)} good picks, {len(picks) - len(full)} dropped as empty, "
        f"{answers.count(None)} groups without a choice, best {len(hunt.best)} kept"
    )


def _fact_row(name: str, project: dict, facts: dict[str, int]) -> str:
    cells = (
        name,
        facts["code_kb"],
        facts["text_kb"],
        facts["tests"],
        project["licence"],
        project["changed"][:7],
        project["about"][:170],
    )
    return " | ".join(map(str, cells))


def parse_best(answer: str, known) -> dict[str, str]:
    return {n: take.strip()[:120] for n, take in BEST_LINE.findall(answer) if n in known}


def read(job: Job, hunt: Hunt) -> str:
    waiting = [name for name in hunt.best if name not in hunt.reviews]

    def review(name: str) -> dict | None:
        files = sorted(github.files(name), key=lambda file: -file[1])
        shown = [
            f"{path} ({max(size // 1000, 1)}k)"
            for path, size in files
            if CODE.search(path) or path.endswith(".md")
        ]
        listing = f"{len(files)} files: " + ", ".join(shown[:FILES_SHOWN])
        page = github.front_page(name)[:FRONT_PAGE_CHARS]
        prompt = prompts.read(job, name, hunt.projects[name], listing, page)
        return ask_until(prompt, parse_review)

    with ThreadPoolExecutor(WORKERS) as pool:
        answers = dict(zip(waiting, pool.map(review, waiting)))
    hunt.reviews |= {name: answer for name, answer in answers.items() if answer}
    strong = sum(review["score"] >= 7 for review in hunt.reviews.values())
    unanswered = list(answers.values()).count(None)
    return f"{len(answers)} front pages read, {unanswered} without an answer, {strong} scored 7 or more"


def parse_review(answer: str) -> dict | None:
    """The findings, or None when the model left out the score or most of the lines."""
    lines = {label.lower(): text.strip()[:260] for label, text in REVIEW_LINE.findall(answer)}
    score = re.match(r"\d+", lines.pop("score", ""))
    if not score or len(lines) < 4:
        return None
    return {"score": min(int(score[0]), 10), **lines}
