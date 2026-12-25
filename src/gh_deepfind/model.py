"""One question to any language model with an OpenAI-compatible address.

LLM_BASE_URL  default http://localhost:11434/v1 (Ollama on this computer)
LLM_MODEL     the model's name; required
LLM_API_KEY   only if the address needs one; it is read here, never stored or printed
"""

import json
import os
import sys
import urllib.request
from collections.abc import Callable

LOCAL_OLLAMA = "http://localhost:11434/v1"
TRIES = 2
TIMEOUT = 120  # seconds; a small local model can be slow


def ask(prompt: str) -> str:
    base = os.environ.get("LLM_BASE_URL", LOCAL_OLLAMA).rstrip("/")
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("LLM_API_KEY", "").strip():
        headers["Authorization"] = f"Bearer {key}"
    body = {
        "model": os.environ["LLM_MODEL"],
        "messages": [{"role": "user", "content": prompt}],
    }
    request = urllib.request.Request(f"{base}/chat/completions", json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)["choices"][0]["message"]["content"] or ""


def ask_until(prompt: str, parse: Callable):
    """Ask again when the answer cannot be used; None when no try gave a usable one."""
    for _ in range(TRIES):
        try:
            if usable := parse(ask(prompt)):
                return usable
            problem = "nothing usable in its answer"
        except OSError as error:
            problem = str(error)
        except (ValueError, LookupError):  # the details could quote the key, so they stay out
            problem = "not the answer of an OpenAI-compatible address"
    print(f"The model did not help: {problem}", file=sys.stderr)
    return None
