"""Command line: gh-deepfind JOB [--step search|sift|top|read|show] [options]"""

import argparse
import os
import shutil
from pathlib import Path

from gh_deepfind import __version__
from gh_deepfind.hunt import Hunt, load_jobs
from gh_deepfind.judge import read, sift, top
from gh_deepfind.roads import search

STEPS = ("search", "sift", "top", "read")


def show(hunt: Hunt) -> str:
    """The reviewed projects, best first."""
    lines = []
    for name, review in sorted(hunt.reviews.items(), key=lambda item: -item[1]["score"]):
        project = hunt.projects[name]
        lines += [
            f"{review['score']:2}/10  {name}  ({project['stars']} stars, {project['licence']}, "
            f"last change {project['changed']})",
            f"       found by {'; '.join(project['found_by'])}",
            *(
                f"       {label}: {review[label]}"
                for label in ("new", "proof", "catch", "test")
                if label in review
            ),
        ]
    return "\n".join(lines) or "Nothing reviewed yet."


def parse_options(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="gh-deepfind", description="Find the GitHub projects that stars hide."
    )
    parser.add_argument("job", help="a name in the jobs file")
    parser.add_argument("--jobs", type=Path, default=Path("jobs.json"), help="the jobs file")
    parser.add_argument("--data", type=Path, default=Path("data"), help="where results are kept")
    parser.add_argument("--step", choices=[*STEPS, "show"], help="do only this step")
    parser.add_argument("--keep", type=int, default=24, help="projects to open (default 24)")
    parser.add_argument("--links", type=int, default=260, help="most links to follow (default 260)")
    parser.add_argument("--version", action="version", version=__version__)
    options = parser.parse_args(argv)
    if not options.jobs.is_file():
        parser.error(f"no jobs file at {options.jobs}; start from examples/jobs.json")
    steps = [options.step] if options.step else STEPS
    if "LLM_MODEL" not in os.environ and set(steps) & {"sift", "top", "read"}:
        parser.error("set LLM_MODEL (and LLM_BASE_URL if it is not a local Ollama)")
    if set(steps) & {"search", "top", "read"} and not shutil.which("gh"):
        parser.error("the GitHub command line is missing: https://cli.github.com")
    return options


def main(argv: list[str] | None = None) -> int:
    options = parse_options(argv)
    jobs = load_jobs(options.jobs)
    if options.job not in jobs:
        print(f"No job {options.job!r}. Known jobs: {', '.join(jobs)}")
        return 2
    job, path = jobs[options.job], options.data / f"{options.job}.json"
    hunt = Hunt.load(path)
    actions = {
        "search": lambda: search(job, hunt, options.links),
        "sift": lambda: sift(job, hunt),
        "top": lambda: top(job, hunt, options.keep),
        "read": lambda: read(job, hunt),
    }
    for step in STEPS:
        if options.step in (None, step):
            print(f"{step}: {actions[step]()}", flush=True)
            hunt.save(path)
    if options.step in (None, "show"):
        print(show(hunt))
    return 0
