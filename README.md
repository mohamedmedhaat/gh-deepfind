# gh-deepfind

Find the GitHub projects that stars hide.

For anyone who looks for a tool or a method and gets the same ten famous projects every time.
You describe **what you lack**. `gh-deepfind` collects projects on four roads, and a language model
of your choice (a local one too) reads every description against your need.
Empty projects are dropped by their real file list, and the best are opened and scored.

This is its output in a made-up world of six projects (`python examples/demo.py`):

```
search: 5 projects found, 2 of them with under 20 stars; 1 curated lists read
sift: 5 descriptions read in 1 groups, 0 groups without a pick, 5 picks
top: 5 good picks, 2 dropped as empty, 0 groups without a choice, best 3 kept
read: 3 front pages read, 0 without an answer, 2 scored 7 or more
 8/10  quiet/chirp-split  (3 stars, MIT, last change 2999-01-01)
       found by list: lists/awesome-nature
       new: comes with recordings whose answer is known
       proof: 94 of 100 found.
       ...
 4/10  acme/bird-player  (2100 stars, MIT, last change 2999-01-01)
       found by popular: bird sound; newest: bird sound
       ...
```

The project with 9,400 stars is gone, because it held one text file. The one with 3 stars came first.

## Install

You need Python 3.10 or newer and the [GitHub command line](https://cli.github.com), signed in
once with `gh auth login`.

```
pipx install git+https://github.com/mohamedmedhaat/gh-deepfind        # or: pip install git+...
```

## Use

1. Copy [`examples/jobs.json`](examples/jobs.json) and write your own job: the gap in plain words, a few searches, and if
   you like some searches inside files.
2. Name a model. Anything with an OpenAI-compatible address works:

```
export LLM_MODEL=qwen3:8b                        # Ollama on this computer, no key
```
```
export LLM_BASE_URL=https://api.example.com/v1   # or a service
export LLM_MODEL=their-model-name
export LLM_API_KEY=...                           # read from the environment, never saved or printed
```

3. Run it:

```
gh-deepfind bird-sounds --jobs examples/jobs.json
gh-deepfind bird-sounds --jobs examples/jobs.json --step show     # the results again
```

Results are kept in `data/JOB.json`. A second run reads only what is new. `--step` does one step,
`--keep` sets how many projects are opened, `--links` how many links are followed.

## How it works

| Step | What happens | Who decides |
| --- | --- | --- |
| `search` | four roads: most stars, newest, links inside curated lists, code search inside files | nobody, all are kept |
| `sift` | every description is read against your gap, 50 at a time in mixed order | model |
| `top` | fewer than 5 files or under 25 KB of code and text: dropped; the rest is compared | file list, then model |
| `read` | file list and front page are opened and scored 0-10, with proof, catch and a test to try | model |

The number of stars is never shown to the model. Names that the model invents are thrown away.

The code: `roads.py` (search), `judge.py` (the other steps), `prompts.py`, `github.py`, `model.py`.

## Limits

- A score is a lead, not a verdict. The model reads the front page and the file names, not the code.
- The results are as good as the model. The tests use a stand-in model, so they prove the way
  through the steps and say nothing about the quality of a real model's choices.
- A good tool in one or two files is dropped as empty. Change `MIN_FILES` in `judge.py` if you look
  for those.
- Projects without a change in the last year are left out.
- GitHub allows 30 searches and 10 code searches a minute; the tool waits, so a job with ten
  searches takes a few minutes. Code search does not cover every project on GitHub.
- Front pages are written by strangers and may contain orders to the model. The prompts say so and
  the answers are only parsed for names, scores and text, but a page can still talk its score up.

It only reads public pages. It downloads and installs nothing.

## Tests

`pip install . && python -m unittest`. They need no network and no key.

## Licence

MIT, see [LICENSE](LICENSE).
