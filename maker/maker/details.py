"""What a person tells us about a lecture: title, credit, licence and link.

Kept in work/<lecture-id>/lecture.json. The model never sees or writes these.
"""

import json
from pathlib import Path

from maker.files import write_json_atomic
from maker.video import MakerError

FIELDS = ("title", "credit", "licence", "url")


def load_details(folder):
    path = Path(folder) / "lecture.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def apply_details(lesson, details):
    """Put the title, credit, licence and link on every source of a lesson."""
    for source in lesson["sources"]:
        if details.get("title"):
            source["title"] = details["title"] + (" (notes)" if source["kind"] == "notes" else "")
        for field in ("credit", "licence"):
            source.pop(field, None)
            if details.get(field):
                source[field] = details[field]
        source.pop("url", None)
        if details.get("url") and source["kind"] == "video":
            source["url"] = details["url"]
    return lesson


def save_details(folder, **changes):
    """Save the details that were given, and update a lesson already written from this lecture."""
    folder = Path(folder)
    details = load_details(folder)
    for field, value in changes.items():
        if field not in FIELDS:
            raise MakerError(f"Unknown lecture detail '{field}'.")
        if value is not None:
            details[field] = value.strip()
    if details.get("url") and not details["url"].startswith(("http://", "https://")):
        raise MakerError("The link must start with http:// or https://")
    folder.mkdir(parents=True, exist_ok=True)
    write_json_atomic(folder / "lecture.json", details)

    lesson_path = folder / "lesson.json"
    if lesson_path.exists():
        lesson = json.loads(lesson_path.read_text(encoding="utf-8"))
        write_json_atomic(lesson_path, apply_details(lesson, details))
    return details
