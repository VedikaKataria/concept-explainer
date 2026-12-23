"""Check a lesson against its sources: lesson.json + sources.json -> check.json

Two separate checks:
  1. The model compares every sentence and every answer with the idea's own source
     chunks and marks it supported, unsupported or unclear.
  2. For questions about a search, the model only says what is being asked. The answer
     is then calculated in code and compared with the option marked correct.

The lesson is blocked if anything is unsupported or miscalculated.
"""

import hashlib
import json
from pathlib import Path

from maker.files import write_json_atomic
from maker.ideas import MATERIAL_RULE, STRINGS, chunks_as_text, image_paths, obj, read_json, with_some_stills
from maker.model import ask
from maker.search import describe, found_position, most_checks, positions_checked
from maker.sources import split_sentences

VERDICTS = ["supported", "unsupported", "unclear"]
ASKS = ["checks-for-target", "most-checks", "is-it-found", "position", "other"]

CHECK_SCHEMA = obj({
    "claims": {"type": "array", "items": obj({
        "claimId": {"type": "string"},
        "verdict": {"type": "string", "enum": VERDICTS},
        "evidenceIds": STRINGS,
        "reason": {"type": "string"},
    })},
    "questions": {"type": "array", "items": obj({
        "ideaId": {"type": "string"},
        "asks": {"type": "string", "enum": ASKS},
        "algorithm": {"type": "string", "enum": ["linear", "binary"]},
        "values": {"type": ["array", "null"], "items": {"type": "number"}},
        "target": {"type": ["number", "null"]},
        "length": {"type": ["integer", "null"]},
        "options": {"type": "array", "items": obj({
            "number": {"type": ["number", "null"]},
            "found": {"type": ["boolean", "null"]},
        })},
    })},
})

CHECK_INSTRUCTIONS = f"""You check a lesson against the lecture it was made from. Be strict: students will trust it.
{MATERIAL_RULE} The lesson being checked may also be wrong, so never use it as evidence for itself.

For every claim, give its claimId and a verdict:
- supported: the idea's evidence says it, or it follows from the evidence by simple reasoning or arithmetic
- unsupported: the evidence contradicts it, or it states a fact the evidence does not contain
- unclear: you cannot tell
List the evidenceIds you used, copied exactly, and a short reason. Evidence whose id starts with "computed-" was
calculated by a program and is always right. An option claim covers its feedback too. For an option marked
wrong, judge whether it really is wrong and whether the feedback is true.

For every question, say what it asks. Do not say whether the marked answer is right:
- asks: checks-for-target (how many checks to find or miss one target), most-checks (the worst case for a list of
  some length), is-it-found (does the search find it), position (where it is found), or other
- algorithm; values and target if the question names its own, otherwise null for those in the graphic;
  length of the list, for most-checks
- options: one entry per option in the same order. number is the number the option states, or null.
  found is true or false if the option says the target is found or not found, or null."""


def lesson_fingerprint(lesson):
    """Covers what was checked. Correcting a credit or licence later does not undo the check."""
    text = json.dumps(lesson["ideas"], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def list_claims(idea):
    """Break an idea into numbered claims: each sentence, and each answer with its feedback."""
    claims = [{"claimId": f"{idea['id']}/explanation-{n}", "text": s}
              for n, s in enumerate(split_sentences(idea["explanation"]), start=1)]
    for n, o in enumerate(idea["question"]["options"], start=1):
        claims.append({"claimId": f"{idea['id']}/option-{n}", "question": idea["question"]["prompt"],
                       "option": o["text"], "markedAs": "correct" if o["correct"] else "wrong",
                       "feedback": o["feedback"]})
    return claims


def chunks_for(idea, record):
    """The chunks an idea's sourceRefs point at."""
    found = []
    for c in record["chunks"]:
        for ref in idea["sourceRefs"]:
            place = (c.get("page") == ref["page"]) if "page" in ref else (
                c.get("start", c.get("time")) == ref["startSeconds"])
            if c["sourceId"] == ref["sourceId"] and place:
                found.append(c)
                break
    return found


def computed_evidence(idea):
    data = idea["graphic"]["data"]
    return {"id": f"computed-{idea['id']}", "kind": "computed",
            "text": describe(data["values"], data["target"], data["algorithm"])}


def judge_claims(claims, answers, evidence_ids):
    """Accept a verdict only if it is for a real claim and, when supported, names real evidence."""
    by_id = {a["claimId"]: a for a in answers}
    results = []
    for claim in claims:
        a = by_id.get(claim["claimId"])
        if a is None:
            verdict, evidence, reason = "unclear", [], "the checker skipped this claim"
        else:
            verdict, reason = a["verdict"], a["reason"]
            evidence = [e for e in a["evidenceIds"] if e in evidence_ids]
            if verdict == "supported" and not evidence:
                verdict, reason = "unclear", "called supported, but no real evidence was named"
        results.append({"claimId": claim["claimId"], "verdict": verdict, "evidenceIds": evidence, "reason": reason})
    return results


def right_answer(asked, data):
    """Calculate the answer in code. None means this kind of question cannot be calculated."""
    values = asked["values"] or data["values"]
    target = data["target"] if asked["target"] is None else asked["target"]
    algorithm = asked["algorithm"]
    if asked["asks"] == "checks-for-target":
        return len(positions_checked(values, target, algorithm))
    if asked["asks"] == "most-checks":
        length = asked["length"] or len(values)
        return most_checks(length, algorithm)
    if asked["asks"] == "is-it-found":
        return found_position(values, target, algorithm) is not None
    if asked["asks"] == "position":
        return found_position(values, target, algorithm)
    return None


def recalculate(idea, asked):
    """Compare the option marked correct with the answer calculated in code."""
    result = {"ideaId": idea["id"], "status": "not-calculated", "calculated": None, "marked": None}
    options = idea["question"]["options"]
    if asked is None or len(asked["options"]) != len(options):
        return result
    answer = right_answer(asked, idea["graphic"]["data"])
    if answer is None:
        return result
    field = "found" if asked["asks"] == "is-it-found" else "number"
    marked = next(a[field] for a, o in zip(asked["options"], options) if o["correct"])
    if marked is None:
        return result
    return {**result, "status": "right" if marked == answer else "miscalculated",
            "calculated": answer, "marked": marked}


def check(lesson, record, model, folder, max_images=12, log_path=None):
    """Check one lesson and return the report. Used by the job and by maker.measure."""
    chunks, claims, blocks = {}, [], []
    for idea in lesson["ideas"]:
        own = chunks_for(idea, record)
        chunks.update({c["id"]: c for c in own})
        computed, own_claims = computed_evidence(idea), list_claims(idea)
        claims.append((own_claims, {c["id"] for c in own} | {computed["id"]}))
        blocks.append(
            f"IDEA {idea['id']}: {idea['title']}\n"
            f"Evidence ids: {', '.join([c['id'] for c in own] + [computed['id']])}\n"
            f"{json.dumps(computed)}\n"
            f"Graphic: {json.dumps(idea['graphic']['data'])}\n"
            "Claims:\n" + "\n".join(json.dumps(c, ensure_ascii=False) for c in own_claims))
    shown = with_some_stills(list(chunks.values()), max_images)
    text = "Lecture material:\n" + chunks_as_text(shown) + "\n\nLesson to check:\n\n" + "\n\n".join(blocks)

    reply = ask(model, "check-lesson", CHECK_INSTRUCTIONS, text, CHECK_SCHEMA,
                images=image_paths(shown, folder), log_path=log_path)

    asked = {q["ideaId"]: q for q in reply["questions"]}
    results = [r for own_claims, ids in claims for r in judge_claims(own_claims, reply["claims"], ids)]
    questions = [recalculate(idea, asked.get(idea["id"])) for idea in lesson["ideas"]]
    counts = {v: sum(r["verdict"] == v for r in results) for v in VERDICTS}
    counts["miscalculated"] = sum(q["status"] == "miscalculated" for q in questions)
    return {"lessonFingerprint": lesson_fingerprint(lesson),
            "blocked": counts["unsupported"] > 0 or counts["miscalculated"] > 0,
            "counts": counts, "claims": results, "questions": questions}


def check_lesson(folder, model, max_images):
    folder = Path(folder)
    report = check(read_json(folder / "lesson.json"), read_json(folder / "sources.json"), model, folder,
                   max_images, folder / "model-calls.jsonl")
    print("    " + ", ".join(f"{n} {name}" for name, n in report["counts"].items()))
    for c in report["claims"]:
        if c["verdict"] != "supported":
            print(f"    {c['verdict']}: {c['claimId']}: {c['reason']}")
    for q in report["questions"]:
        if q["status"] == "miscalculated":
            print(f"    miscalculated: {q['ideaId']}: marked {q['marked']}, but code gives {q['calculated']}")
    print("    BLOCKED: fix the lesson before publishing" if report["blocked"] else "    ready to publish")
    return write_json_atomic(folder / "check.json", report)
