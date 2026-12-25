import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))
import demo

from gh_deepfind import github, judge, model, roads
from gh_deepfind.hunt import Hunt, load_jobs


class WholeHuntTest(unittest.TestCase):
    def test_unknown_projects_win_over_famous_empty_ones(self):
        with tempfile.TemporaryDirectory() as folder:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(demo.run_demo(Path(folder)), 0)
            hunt = Hunt.load(Path(folder) / "birds.json")
        self.assertEqual(
            {name: review["score"] for name, review in hunt.reviews.items()},
            {"quiet/chirp-split": 8, "nobody/garden-ears": 8, "acme/bird-player": 4},
        )
        self.assertIn("bigname/bird-ai", hunt.picks)
        self.assertNotIn("bigname/bird-ai", hunt.best)
        self.assertIn("2 dropped as empty", output.getvalue())

    def test_each_road_leaves_its_name(self):
        with demo.fake_github():
            hunt = Hunt()
            roads.search(load_job(), hunt)
        self.assertEqual(
            hunt.projects["acme/bird-player"]["found_by"],
            ["popular: bird sound", "newest: bird sound"],
        )
        self.assertEqual(
            hunt.projects["quiet/chirp-split"]["found_by"], ["list: lists/awesome-nature"]
        )
        self.assertTrue(hunt.projects["nobody/garden-ears"]["found_by"][0].startswith("file: "))
        self.assertNotIn("other/leaf-id", hunt.projects)  # its line is not about birds

    def test_sift_reads_a_description_only_once(self):
        with demo.fake_github(), demo.fake_model():
            hunt = Hunt()
            roads.search(load_job(), hunt)
            judge.sift(load_job(), hunt)
            self.assertTrue(judge.sift(load_job(), hunt).startswith("0 descriptions read"))


def load_job():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "jobs.json"
        path.write_text(json.dumps(demo.JOBS))
        return load_jobs(path)["birds"]


class FactsTest(unittest.TestCase):
    def test_file_list_is_measured_without_foreign_code(self):
        facts = judge.file_facts(
            [
                ("src/main.py", 20_000),
                ("tests/test_main.py", 6_000),
                ("README.md", 4_000),
                ("node_modules/big/index.js", 900_000),
                ("package-lock.json", 500_000),
                ("photo.png", 700_000),
            ]
        )
        self.assertEqual(facts, {"files": 4, "code_kb": 26, "text_kb": 4, "tests": 1})

    def test_empty_means_few_files_or_little_in_them(self):
        def empty(files, code_kb):
            return judge.is_empty({"files": files, "code_kb": code_kb, "text_kb": 5})

        self.assertFalse(empty(5, 20))
        self.assertTrue(empty(4, 20))
        self.assertTrue(empty(5, 19))


class AnswerTest(unittest.TestCase):
    def test_picks_accept_loose_formatting_but_no_invented_names(self):
        answer = (
            "Here you go:\n1. a/one | 5 | fits\n- `b/two` | 3 | maybe\n"
            "**0x/three** | 4/5 | good\nz/invented | 5 | not in the list\n"
        )
        picks = judge.parse_picks(answer, ["a/one", "b/two", "0x/three"])
        self.assertEqual(
            {n: p["score"] for n, p in picks.items()}, {"a/one": 5, "b/two": 3, "0x/three": 4}
        )

    def test_review_needs_a_score_and_most_lines(self):
        lines = "NEW: a\nPROOF: b\nREAL: c\nCATCH: d\nTEST: e"
        self.assertEqual(judge.parse_review(f"**SCORE:** 7/10\n{lines}")["score"], 7)
        self.assertIsNone(judge.parse_review(lines))
        self.assertIsNone(judge.parse_review("SCORE: 9\nNEW: a"))


class ModelTest(unittest.TestCase):
    def test_key_is_not_printed_when_a_call_fails(self):
        secret = "made-up\nkey"  # a line break makes the header invalid, and Python quotes it
        env = {"LLM_API_KEY": secret, "LLM_MODEL": "x", "LLM_BASE_URL": "http://127.0.0.1:9"}
        with (
            patch.dict(os.environ, env),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertIsNone(model.ask_until("hello", str))
        self.assertIn("The model did not help", errors.getvalue())
        self.assertNotIn("made-up", errors.getvalue())


class GitHubTest(unittest.TestCase):
    def answers(self, *results):
        done = [subprocess.CompletedProcess([], code, out, err) for code, out, err in results]
        return patch.object(github.subprocess, "run", side_effect=done)

    def test_waits_for_the_rate_limit_and_tries_again(self):
        limited = (1, "", "API rate limit exceeded")
        with self.answers(limited, (0, '{"a": 1}', "")), patch.object(github.time, "sleep") as nap:
            self.assertEqual(github.get("x"), {"a": 1})
        nap.assert_called_once_with(github.RATE_LIMIT_WAIT)

    def test_missing_page_is_not_an_error(self):
        with self.answers((1, "", "gh: Not Found (HTTP 404)")):
            self.assertEqual(github.front_page("a/b"), "")


if __name__ == "__main__":
    unittest.main()
