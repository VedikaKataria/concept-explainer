"""Measure the checker: how many deliberate mistakes does it catch, and how much does it wrongly flag?

Usage:
    python -m maker.measure path/to/mistakes.json

The file lists mistakes to plant in finished lessons (work/<lesson>/lesson.json):
    {"lesson": "id", "ideaId": "...", "in": "explanation", "find": "...", "replace": "..."}
    {"lesson": "id", "ideaId": "...", "in": "question", "find": "...", "replace": "..."}
    {"lesson": "id", "ideaId": "...", "markCorrect": 2}      marks that option correct instead

Each copy of a lesson carries at most one mistake per idea. The untouched lessons are
checked too: read them yourself first, because every claim flagged there counts as a
false alarm. Finished checks are kept in work/checker-measure/, so a stopped run carries on.
"""

import argparse
import copy
import json
import sys
from pathlib import Path

from maker.check import check, lesson_fingerprint, list_claims
from maker.files import write_json_atomic
from maker.gemini import GeminiModel
from maker.ideas import read_json
from maker.settings import WORK_ROOT, load_settings
from maker.video import MakerError, check_lecture_id


def replace_once(text, find, new):
    if text.count(find) != 1:
        raise MakerError(f"'{find}' must appear exactly once, but appears {text.count(find)} times.")
    return text.replace(find, new)


def plant(lesson, mistake):
    """Put one mistake into the lesson."""
    idea = next((i for i in lesson["ideas"] if i["id"] == mistake["ideaId"]), None)
    if idea is None:
        raise MakerError(f"'{lesson['id']}' has no idea '{mistake['ideaId']}'.")
    if "markCorrect" in mistake:
        for n, option in enumerate(idea["question"]["options"], start=1):
            option["correct"] = n == mistake["markCorrect"]
    elif mistake["in"] == "explanation":
        idea["explanation"] = replace_once(idea["explanation"], mistake["find"], mistake["replace"])
    else:
        text = json.dumps(idea["question"], ensure_ascii=False)
        idea["question"] = json.loads(replace_once(text, mistake["find"], mistake["replace"]))


def make_copies(mistakes):
    """Group mistakes so that no copy has two in the same idea. Returns [(lesson id, [mistakes])]."""
    copies = []
    for m in mistakes:
        for lesson_id, group in copies:
            if lesson_id == m["lesson"] and all(g["ideaId"] != m["ideaId"] for g in group):
                group.append(m)
                break
        else:
            copies.append((m["lesson"], [m]))
    return copies


def verdict_on(mistake, original, changed, report):
    """'caught', 'unclear' or 'missed' for one planted mistake."""
    def claims(lesson):
        idea = next(i for i in lesson["ideas"] if i["id"] == mistake["ideaId"])
        return {json.dumps(c, sort_keys=True): c["claimId"] for c in list_claims(idea)}
    before, after = claims(original), claims(changed)
    touched = {claim_id for text, claim_id in after.items() if text not in before}
    verdicts = {c["verdict"] for c in report["claims"] if c["claimId"] in touched}
    miscalculated = any(q["ideaId"] == mistake["ideaId"] and q["status"] == "miscalculated"
                        for q in report["questions"])
    if "unsupported" in verdicts or miscalculated:
        return "caught"
    return "unclear" if "unclear" in verdicts else "missed"


def measure(mistakes, model, work_root=WORK_ROOT, max_images=12):
    work_root = Path(work_root)
    kept = work_root / "checker-measure"
    kept.mkdir(parents=True, exist_ok=True)
    copies = make_copies(mistakes)
    lessons = {i: read_json(work_root / check_lecture_id(i) / "lesson.json") for i, _ in copies}

    changed_lessons = []
    for lesson_id, group in copies:  # plant everything first, so a typing error costs no calls
        changed = copy.deepcopy(lessons[lesson_id])
        for m in group:
            plant(changed, m)
        changed_lessons.append(changed)

    def checked(lesson):
        path = kept / f"{lesson['id']}-{lesson_fingerprint(lesson)}.json"
        if not path.exists():
            folder = work_root / lesson["id"]
            write_json_atomic(path, check(lesson, read_json(folder / "sources.json"), model, folder, max_images,
                                          kept / "model-calls.jsonl"))
        return read_json(path)

    results = []
    for (lesson_id, group), changed in zip(copies, changed_lessons):
        report = checked(changed)
        results += [{**m, "result": verdict_on(m, lessons[lesson_id], changed, report)} for m in group]

    clean = {i: checked(lesson) for i, lesson in lessons.items()}
    flagged = [{"lesson": i, **c} for i, r in clean.items() for c in r["claims"] if c["verdict"] == "unsupported"]
    flagged += [{"lesson": i, **q} for i, r in clean.items() for q in r["questions"] if q["status"] == "miscalculated"]
    return {
        "mistakes": len(results),
        **{k: sum(r["result"] == k for r in results) for k in ("caught", "unclear", "missed")},
        "correctClaims": sum(len(r["claims"]) for r in clean.values()),
        "wronglyFlagged": sum("claimId" in f for f in flagged),
        "wronglyMiscalculated": sum("claimId" not in f for f in flagged),
        "unclearOnCorrectClaims": sum(r["counts"]["unclear"] for r in clean.values()),
        "results": results, "flagged": flagged,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m maker.measure", description=__doc__.splitlines()[0])
    parser.add_argument("mistakes", help="JSON file listing the mistakes to plant")
    args = parser.parse_args(argv)
    try:
        mistakes = read_json(args.mistakes)
        settings = load_settings()["model"]
        copies = make_copies(mistakes)
        checks = len(copies) + len({i for i, _ in copies})
        model = GeminiModel({**settings, "max_calls": checks + 6})  # a few spare for retries
        report = measure(mistakes, model, max_images=settings["max_images"])
    except FileNotFoundError as e:
        print(f"error: no such file: {e.filename}")
        return 1
    except MakerError as e:
        print(f"error: {e}")
        return 1
    out = write_json_atomic(WORK_ROOT / "checker-measure.json", report)
    print(f"Caught {report['caught']} of {report['mistakes']} planted mistakes "
          f"({report['unclear']} marked unclear, {report['missed']} missed).")
    print(f"Wrongly flagged {report['wronglyFlagged']} of {report['correctClaims']} correct claims, and "
          f"{report['wronglyMiscalculated']} correct answer(s). Details: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
