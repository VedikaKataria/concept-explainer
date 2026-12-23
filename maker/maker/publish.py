"""Copy a checked lesson into the public site.

Usage:
    python -m maker.publish lecture-id [--replace]

Refuses unless the lesson is valid, passed its check, has not changed since, and
every source has a licence. It only copies the file: it goes online when you commit and push.
"""

import argparse
import sys
from pathlib import Path

from maker.check import lesson_fingerprint
from maker.files import write_json_atomic
from maker.ideas import read_json
from maker.settings import REPO_ROOT, WORK_ROOT
from maker.validate import validate_lesson
from maker.video import MakerError, check_lecture_id

LESSONS_DIR = REPO_ROOT / "web" / "public" / "lessons"


def reasons_not_to_publish(folder):
    folder = Path(folder)
    if not (folder / "lesson.json").exists():
        return ["there is no finished lesson yet"]
    if not (folder / "check.json").exists():
        return ["the lesson has not been checked yet"]
    lesson, report = read_json(folder / "lesson.json"), read_json(folder / "check.json")
    reasons = validate_lesson(lesson)
    if reasons:
        return reasons
    if report["lessonFingerprint"] != lesson_fingerprint(lesson):
        reasons.append("the lesson changed after it was checked")
    if report["blocked"]:
        reasons.append(f"the check found {report['counts']['unsupported']} unsupported claim(s) and "
                       f"{report['counts']['miscalculated']} miscalculated answer(s)")
    if any(not s.get("licence", "").strip() for s in lesson["sources"]):
        reasons.append("the licence is not filled in")
    return reasons


def publish(lecture_id, replace=False, work_root=WORK_ROOT, lessons_dir=LESSONS_DIR):
    folder = Path(work_root) / check_lecture_id(lecture_id)
    reasons = reasons_not_to_publish(folder)
    if reasons:
        raise MakerError(f"'{lecture_id}' was not published: " + "; ".join(reasons))
    lesson, target = read_json(folder / "lesson.json"), Path(lessons_dir) / f"{lecture_id}.json"
    if target.exists() and not replace and read_json(target) != lesson:
        raise MakerError(f"A different lesson called '{lecture_id}' is already on the site. Use --replace to overwrite it.")
    return write_json_atomic(target, lesson)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m maker.publish", description=__doc__.splitlines()[0])
    parser.add_argument("lecture_id")
    parser.add_argument("--replace", action="store_true", help="overwrite a lesson with the same id")
    args = parser.parse_args(argv)
    try:
        print(f"Copied to {publish(args.lecture_id, args.replace)}\nCommit and push it to put it online.")
    except MakerError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
