"""Check a lesson file.

Usage:
    python -m maker.validate path/to/lesson.json

Step 1 checks the file against lesson.schema.json (shape and types).
Step 2 checks the rules a schema cannot express well:
  - source ids are unique, idea ids are unique
  - every sourceRef points at a source that exists
  - a video ref uses startSeconds, a notes ref uses page
  - each question has exactly one correct option
  - binary search values are sorted, unless allowUnsorted is true
Step 2 only runs when step 1 passes, because the rules assume the right shape.
"""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "lesson.schema.json"


def load_schema():
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def where(path):
    """Turn a path like ['ideas', 0, 'title'] into 'ideas[0].title'."""
    text = ""
    for part in path:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else part
    return text or "(top level)"


def schema_errors(lesson, schema):
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(lesson), key=lambda e: list(e.absolute_path))
    return [f"{where(e.absolute_path)}: {e.message}" for e in errors]


def find_duplicates(ids):
    seen, dupes = set(), []
    for i in ids:
        if i in seen and i not in dupes:
            dupes.append(i)
        seen.add(i)
    return dupes


def rule_errors(lesson):
    errors = []

    source_ids = [s["id"] for s in lesson["sources"]]
    for dupe in find_duplicates(source_ids):
        errors.append(f"sources: the id '{dupe}' is used more than once")

    idea_ids = [idea["id"] for idea in lesson["ideas"]]
    for dupe in find_duplicates(idea_ids):
        errors.append(f"ideas: the id '{dupe}' is used more than once")

    kind_of = {s["id"]: s["kind"] for s in lesson["sources"]}

    for i, idea in enumerate(lesson["ideas"]):
        at = f"ideas[{i}] ('{idea['id']}')"

        for r, ref in enumerate(idea["sourceRefs"]):
            ref_at = f"{at}.sourceRefs[{r}]"
            source_id = ref["sourceId"]
            if source_id not in kind_of:
                errors.append(f"{ref_at}: sourceId '{source_id}' does not match any source")
                continue
            if kind_of[source_id] == "video":
                if "startSeconds" not in ref or "page" in ref:
                    errors.append(f"{ref_at}: '{source_id}' is a video, so give startSeconds (and no page)")
            else:
                if "page" not in ref or "startSeconds" in ref:
                    errors.append(f"{ref_at}: '{source_id}' is notes, so give page (and no startSeconds)")

        correct = sum(1 for o in idea["question"]["options"] if o["correct"])
        if correct != 1:
            errors.append(f"{at}.question: exactly one option must be correct, found {correct}")

        graphic = idea["graphic"]
        if graphic["type"] == "array-search":
            data = graphic["data"]
            values = data["values"]
            is_sorted = all(a <= b for a, b in zip(values, values[1:]))
            if data["algorithm"] == "binary" and not is_sorted and not data.get("allowUnsorted", False):
                errors.append(
                    f"{at}.graphic.data: values must be sorted for binary search "
                    "(set allowUnsorted to true only to show what goes wrong)"
                )

    return errors


def validate_lesson(lesson):
    """Return a list of error messages. An empty list means the lesson is valid."""
    errors = schema_errors(lesson, load_schema())
    if errors:
        return errors
    return rule_errors(lesson)


def validate_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            lesson = json.load(f)
    except FileNotFoundError:
        return [f"file not found: {path}"]
    except json.JSONDecodeError as e:
        return [f"not valid JSON: line {e.lineno}, column {e.colno}: {e.msg}"]
    return validate_lesson(lesson)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m maker.validate path/to/lesson.json")
        return 2
    path = argv[0]
    errors = validate_file(path)
    if errors:
        print(f"{path}: {len(errors)} problem(s)")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"{path}: valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
