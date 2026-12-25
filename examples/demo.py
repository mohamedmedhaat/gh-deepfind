"""A whole hunt in a made-up world: no network, no key, no sign-in.

    python examples/demo.py

GitHub is replaced by the six projects below. The language model is replaced by a small
server on this computer that follows simple rules; it shows the way, not the quality of a model.
"""

import json
import os
import re
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

from gh_deepfind import cli, github, roads

JOBS = {
    "birds": {
        "gap": "I want to know which birds sing in my garden, offline.",
        "queries": ["bird sound"],
        "code": ['"bird" "spectrogram" filename:README.md'],
    }
}
APP = [
    ("app.py", 60_000),
    ("model.py", 45_000),
    ("README.md", 5_000),
    ("ui.py", 9_000),
    ("setup.py", 900),
]
TESTED = [*APP, ("tests/test_app.py", 12_000), ("tests/known_calls.json", 30_000)]
WORLD = {
    # name: stars, description, files, what its front page says
    "bigname/bird-ai": (9_400, "Bird sound AI, coming soon", [("README.md", 3_000)], "Join us!"),
    "acme/bird-player": (2_100, "Plays bird sound files on your phone", APP, "A player."),
    "lists/awesome-nature": (
        800,
        "A curated collection for nature lovers and bird sound fans",
        [("README.md", 40_000)],
        "- Bird calls: https://github.com/quiet/chirp-split splits recordings\n"
        "- Trees: https://github.com/other/leaf-id names a leaf",
    ),
    "quiet/chirp-split": (3, "Splits long bird recordings into calls", TESTED, "94 of 100 found."),
    "nobody/garden-ears": (1, "Raspberry Pi names each bird it hears", TESTED, "Table of errors."),
    "other/leaf-id": (50, "Names a tree by its leaf", APP, "Leaves."),
}
ROADS = {
    "stars": ["bigname/bird-ai", "acme/bird-player", "lists/awesome-nature"],
    "updated": ["acme/bird-player"],
}
IN_FILES = ["nobody/garden-ears"]


def fake_get(path: str, raw: bool = False):
    """Answers like github.get, from WORLD."""
    if path.startswith("search/repositories"):
        sort = re.search(r"sort=(\w+)", path)[1]
        return {"items": [_facts(name) for name in ROADS[sort]]}
    if path.startswith("search/code"):
        return {"items": [{"repository": {"full_name": name}} for name in IN_FILES]}
    name = "/".join(unquote(path).split("/")[1:3])
    if path.endswith("/readme"):
        return WORLD[name][3]
    if "/git/trees/" in path:
        return {"tree": [{"type": "blob", "path": p, "size": s} for p, s in WORLD[name][2]]}
    return _facts(name)


def _facts(name: str) -> dict:
    stars, about, *_ = WORLD[name]
    return {
        "full_name": name,
        "stargazers_count": stars,
        "description": about,
        "pushed_at": "2999-01-01T00:00:00Z",
        "license": {"spdx_id": "MIT"},
    }


class FakeModel(BaseHTTPRequestHandler):
    """Speaks the OpenAI chat format and follows three simple rules."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        answer = self.answer(body["messages"][0]["content"])
        reply = json.dumps({"choices": [{"message": {"content": answer}}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(reply)

    def answer(self, prompt: str) -> str:
        if "FRONT PAGE:" in prompt:
            return self.review(prompt)
        rows = [row.split(" | ") for row in prompt.split("LIST")[1].splitlines()[1:]]
        if "code KB" in prompt:  # compare: most test files first
            rows.sort(key=lambda row: -int(row[3]))
            return "\n".join(f"{row[0]} | its code and {row[3]} test files" for row in rows)
        return "\n".join(f"{row[0]} | 4 | mentions birds" for row in rows if "ird" in row[1])

    def review(self, prompt: str) -> str:
        files, page = re.search(r"FILES: (.*?)\nFRONT PAGE:\n(.*)", prompt, re.S).groups()
        tested = "test" in files
        return (
            f"SCORE: {8 if tested else 4}\n"
            f"NEW: {'comes with recordings whose answer is known' if tested else 'nothing'}\n"
            f"PROOF: {page.splitlines()[0][:60] if tested and page else 'none'}\n"
            f"REAL: {files.split(':')[0]}\n"
            "CATCH: none seen\n"
            "TEST: run it on ten calls you know"
        )

    def log_message(self, *_):
        pass


@contextmanager
def fake_model():
    """Runs the server and points the tool to it."""
    server = HTTPServer(("127.0.0.1", 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/v1"
    try:
        with patch.dict(os.environ, LLM_BASE_URL=address, LLM_MODEL="made-up", LLM_API_KEY=""):
            yield
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def fake_github():
    with (
        patch.object(github, "get", fake_get),
        patch.object(roads.time, "sleep"),
        patch.object(cli.shutil, "which", return_value="gh"),
    ):
        yield


def run_demo(folder: Path) -> int:
    jobs = folder / "jobs.json"
    jobs.write_text(json.dumps(JOBS))
    with fake_github(), fake_model():
        return cli.main(["birds", "--jobs", str(jobs), "--data", str(folder)])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run_demo(Path(folder))
