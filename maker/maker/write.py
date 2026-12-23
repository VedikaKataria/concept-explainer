"""Write the lesson: plan.json + sources.json -> lesson.json

The model writes the words, picks the numbers for the graphic and writes the question.
This code decides everything that can be decided by rule: the ids, where each idea
came from, the credit and licence, the order of the options, and whether the result
is valid. If it is not, the errors are sent back once.
"""

import hashlib
import json
from pathlib import Path

from maker.details import apply_details, load_details
from maker.files import write_json_atomic
from maker.ideas import GRAPHICS, MATERIAL_RULE, chunks_as_text, image_paths, obj, read_json, with_some_stills
from maker.model import ask
from maker.validate import validate_lesson
from maker.video import MakerError

SUBJECT = "Data structures and algorithms"
TEXT = {"type": "string", "minLength": 1}

GRAPHIC = obj({
    "values": {"type": "array", "minItems": 1, "maxItems": 16, "items": {"type": "integer"}},
    "target": {"type": "integer"},
    "algorithm": {"type": "string", "enum": ["linear", "binary"]},
    "allowUnsorted": {"type": "boolean"},
})
GRAPHIC["type"] = ["object", "null"]

DRAFT_SCHEMA = obj({
    "title": TEXT,
    "ideas": {"type": "array", "minItems": 1, "maxItems": 6, "items": obj({
        "ideaId": TEXT,
        "title": TEXT,
        "explanation": TEXT,
        "graphic": GRAPHIC,
        "noGraphicReason": {"type": "string"},
        "question": obj({
            "prompt": TEXT,
            "options": {"type": "array", "minItems": 2, "maxItems": 4, "items": obj({
                "text": TEXT, "correct": {"type": "boolean"}, "feedback": TEXT})},
        }),
    })},
})

WRITE_INSTRUCTIONS = f"""You write a short interactive lesson for beginners from a lesson plan.
{MATERIAL_RULE}
Write one entry per planned idea, in the same order, copying ideaId exactly.
- explanation: 60 to 120 plain words, in your own words, not copied from the lecturer. Every statement must be
  supported by the idea's chunks or follow from them by simple reasoning.
- graphic: {GRAPHICS}
  Binary search checks the middle box, rounded down when it falls between two. Its values must be sorted from
  smallest to largest. Set allowUnsorted to true only if the idea is what goes wrong when they are not.
  Use up to 16 whole numbers. Positions are counted from 0.
  If this graphic does not show the idea, set graphic to null and say why in noGraphicReason. Never force it.
  If it does fit, noGraphicReason is an empty string.
- question: ask the student to predict something they can then see in the graphic, such as the number of checks
  for its target. Give two to four options, exactly one correct. Base each wrong option on a likely mistake, and
  let its feedback explain that particular mistake. Work the answer out step by step before you write it.
  Do not refer to options by letter or number, because their order will change."""


def option_order(idea_id, options):
    """Mix the options the same way every time, so the right one is not always first."""
    return sorted(options, key=lambda o: hashlib.sha256((idea_id + o["text"]).encode("utf-8")).hexdigest())


def source_refs(chunk_ids, chunks):
    """Turn chunk ids into a lesson's sourceRefs, in lecture order, without repeats."""
    refs = []
    for c in chunks:
        if c["id"] not in chunk_ids:
            continue
        ref = {"sourceId": c["sourceId"]}
        if c["kind"] == "notes":
            ref["page"] = c["page"]
        else:
            ref["startSeconds"] = c.get("start", c.get("time"))
        if ref not in refs:
            refs.append(ref)
    return refs


def build_lesson(lecture_id, draft, plan, record, details):
    """Join the model's words with what this code knows. Returns (lesson, dropped ideas)."""
    written = {i["ideaId"]: i for i in draft["ideas"]}
    ideas, dropped = [], []
    for planned in plan["ideas"]:
        words = written.get(planned["id"])
        if words is None:
            dropped.append({"title": planned["title"], "reason": "the model did not write it"})
            continue
        if words["graphic"] is None:
            reason = words["noGraphicReason"] or "no reason given"
            dropped.append({"title": planned["title"], "reason": f"no graphic fits it: {reason}"})
            continue
        data = dict(words["graphic"])
        if not data["allowUnsorted"]:
            del data["allowUnsorted"]
        ideas.append({
            "id": planned["id"],
            "title": words["title"],
            "explanation": words["explanation"],
            "sourceRefs": source_refs(planned["chunkIds"], record["chunks"]),
            "graphic": {"type": "array-search", "data": data},
            "question": {"prompt": words["question"]["prompt"],
                         "options": option_order(planned["id"], words["question"]["options"])},
        })

    used = {ref["sourceId"] for idea in ideas for ref in idea["sourceRefs"]}
    sources = [{"id": s["id"], "kind": s["kind"], "title": s["title"]} for s in record["sources"] if s["id"] in used]
    lesson = {"id": lecture_id, "title": draft["title"], "subject": SUBJECT, "sources": sources, "ideas": ideas}
    return apply_details(lesson, details), dropped


def write_lesson(folder, model, max_images):
    folder = Path(folder)
    plan, record = read_json(folder / "plan.json"), read_json(folder / "sources.json")
    details, log = load_details(folder), folder / "model-calls.jsonl"

    cited = {c for idea in plan["ideas"] for c in idea["chunkIds"]}
    chunks = with_some_stills([c for c in record["chunks"] if c["id"] in cited], max_images)
    text = ("Lesson plan:\n" + "\n".join(json.dumps(i, ensure_ascii=False) for i in plan["ideas"])
            + "\n\nLecture material:\n" + chunks_as_text(chunks))
    images = image_paths(chunks, folder)

    draft = ask(model, "write-lesson", WRITE_INSTRUCTIONS, text, DRAFT_SCHEMA, images=images, log_path=log)
    lesson, dropped = build_lesson(folder.name, draft, plan, record, details)
    errors = validate_lesson(lesson) if lesson["ideas"] else []
    if errors:
        print(f"    the validator found {len(errors)} problem(s); sending them back once")
        fix = (f"{text}\n\nYour last draft:\n{json.dumps(draft, ensure_ascii=False)}\n\n"
               "A checking program found these problems in it. Send the whole lesson again, corrected:\n- "
               + "\n- ".join(errors))
        draft = ask(model, "fix-lesson", WRITE_INSTRUCTIONS, fix, DRAFT_SCHEMA, images=images, log_path=log)
        lesson, dropped = build_lesson(folder.name, draft, plan, record, details)
        errors = validate_lesson(lesson) if lesson["ideas"] else []

    for d in dropped:
        print(f"    left out '{d['title']}': {d['reason']}")
    write_json_atomic(folder / "dropped.json", dropped)
    if not lesson["ideas"]:
        raise MakerError("No idea in this lecture fits a graphic we have, so there is no lesson to make.")
    if errors:
        raise MakerError("The lesson still has problems after one fix:\n  - " + "\n  - ".join(errors))
    print(f"    wrote '{lesson['title']}' with {len(lesson['ideas'])} idea(s)")
    return write_json_atomic(folder / "lesson.json", lesson)
