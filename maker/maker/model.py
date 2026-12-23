"""One small way for the maker to ask a model for something.

    data = ask(model, task="list-ideas", instructions=..., text=..., schema=..., images=[...])

In:  instructions, text and (optionally) images.
Out: data that matches the given JSON Schema, or a clear ModelError.

A "model" is any object with a name and one method:

    reply(task, instructions, text, images, schema) -> Reply

PretendModel answers from saved files, so the maker can be built and tested
without a real model, an account or the internet. A real provider is a new
class with the same reply method; nothing else in the maker has to change.
"""

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator

from maker.video import MakerError


class ModelError(MakerError):
    """The model could not give a usable answer. The message says why."""


@dataclass
class Reply:
    text: str
    input_tokens: int | None = None  # filled in only if the provider reports them
    output_tokens: int | None = None


class PretendModel:
    """Returns saved answers from files instead of calling a real model.

    For a task called "list-ideas" it reads answers_dir/list-ideas.json.
    For a second attempt it reads list-ideas.attempt2.json if that exists,
    which lets tests check what happens after a bad first reply.
    """

    name = "pretend"

    def __init__(self, answers_dir):
        self.answers_dir = Path(answers_dir)
        self.attempts = {}  # task -> how many times it was asked
        self.requests = []  # everything it was asked, for tests to inspect

    def reply(self, task, instructions, text, images, schema):
        n = self.attempts.get(task, 0) + 1
        self.attempts[task] = n
        self.requests.append({"task": task, "instructions": instructions, "text": text,
                              "images": [str(i) for i in images]})
        candidates = [self.answers_dir / f"{task}.attempt{n}.json", self.answers_dir / f"{task}.json"]
        for path in candidates if n > 1 else candidates[1:]:
            if path.exists():
                return Reply(path.read_text(encoding="utf-8"))
        raise ModelError(f"The pretend model has no saved answer for '{task}' (looked for {candidates[1]}).")


def strip_code_fence(text):
    """Models often wrap JSON in ```json ... ```; take what is inside."""
    match = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, flags=re.DOTALL)
    return match.group(1) if match else text


def parse_and_check(text, schema):
    """Return (data, None) if the reply is JSON matching the schema, else (None, error message)."""
    try:
        data = json.loads(strip_code_fence(text))
    except json.JSONDecodeError as e:
        return None, f"the reply is not valid JSON ({e.msg} at line {e.lineno}, column {e.colno})"
    errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda e: list(e.absolute_path))
    if errors:
        first = errors[0]
        place = "/".join(str(p) for p in first.absolute_path) or "(top level)"
        more = f" (and {len(errors) - 1} more problem(s))" if len(errors) > 1 else ""
        return None, f"at {place}: {first.message}{more}"
    return data, None


def log_call(log_path, entry):
    if log_path is None:
        return
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def ask(model, task, instructions, text, schema, images=(), log_path=None):
    """Ask the model, check the reply against the schema, retry once with the error."""
    images = [Path(i) for i in images]
    for image in images:
        if not image.is_file():
            raise ModelError(f"Image not found: {image}")

    error = None
    for attempt in (1, 2):
        request_text = text
        if error:
            request_text = (f"{text}\n\nYour previous reply could not be used: {error}.\n"
                            "Reply again with only JSON that matches the schema.")
        started = time.perf_counter()
        try:
            reply, failure = model.reply(task, instructions, request_text, images, schema), None
        except ModelError as e:  # no answer at all: log it, then stop
            reply, failure = Reply(""), e
        seconds = round(time.perf_counter() - started, 3)

        data, error = (None, str(failure)) if failure else parse_and_check(reply.text, schema)
        log_call(log_path, {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task": task, "model": model.name, "attempt": attempt, "seconds": seconds,
            "inputTokens": reply.input_tokens, "outputTokens": reply.output_tokens,
            "ok": error is None, "error": error,
        })
        if failure:
            raise failure
        if error is None:
            return data

    raise ModelError(f"The model's reply for '{task}' was still unusable after one retry: {error}")
