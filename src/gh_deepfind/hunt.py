"""What is known about one job so far. Every step adds to it and saves it."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Job:
    """What you are looking for. See examples/jobs.json."""

    gap: str  # what you lack, in plain words
    queries: list[str]
    code: list[str] = field(default_factory=list)  # searches inside files
    about_you: str = ""  # your machine and what you already have


@dataclass
class Hunt:
    projects: dict[str, dict] = field(default_factory=dict)  # by owner/name
    sifted: list[str] = field(default_factory=list)  # names a model has read
    picks: dict[str, dict] = field(default_factory=dict)  # score 1-5 and reason
    best: dict[str, str] = field(default_factory=dict)  # what to take from each
    reviews: dict[str, dict] = field(default_factory=dict)  # score 0-10 and findings

    @classmethod
    def load(cls, path: Path) -> "Hunt":
        return cls(**json.loads(path.read_text("utf-8"))) if path.exists() else cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=1, ensure_ascii=False), "utf-8")


def load_jobs(path: Path) -> dict[str, Job]:
    return {name: Job(**job) for name, job in json.loads(path.read_text("utf-8")).items()}
