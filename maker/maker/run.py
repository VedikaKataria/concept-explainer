"""Run every maker step in order, and pick up where a stopped run left off.

Usage:
    python -m maker.run path/to/lecture.mp4 [--notes path/to/notes.pdf] [--id lecture-id]

Steps: transcribe -> stills -> notes (only with --notes) -> sources.

The state of each step (waiting, running, done, failed) is kept in
work/<lecture-id>/job.json. Each step has a key: a fingerprint of its input
files, its settings and the key of the step before it. Running again skips a
step that is done with the same key and whose output still exists. If an input
or setting changed, that step's key changes, and so do the keys after it, so
that step and every later one run again.
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from maker.files import file_fingerprint, write_json_atomic
from maker.notes import read_notes
from maker.settings import WORK_ROOT, load_settings
from maker.sources import combine
from maker.stills import extract_stills
from maker.transcribe import transcribe_video
from maker.video import MakerError, check_lecture_id, lecture_id_from_path


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def step_key(parts, previous_key):
    """Fingerprint of what a step depends on, including the step before it."""
    text = json.dumps({"parts": parts, "previous": previous_key}, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_job(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def run_job(lecture_id, steps, work_root=WORK_ROOT):
    """Run the steps in order, skipping those already done.

    steps: a list of dicts with
        name:    "transcribe", ...
        parts:   what the step depends on (fingerprints, settings), JSON-friendly
        action:  a function with no arguments that does the work
        outputs: files the step makes; if one is missing, the step runs again
    """
    folder = Path(work_root) / lecture_id
    folder.mkdir(parents=True, exist_ok=True)
    job_path = folder / "job.json"
    previous_run = {s["name"]: s for s in load_job(job_path).get("steps", [])}

    for leftover in folder.rglob("*.partial.*"):
        leftover.unlink()  # half-written files from a run that crashed

    # Work out every step's key and whether it is already done.
    records, key, redo_from_here = [], None, False
    for step in steps:
        key = step_key(step["parts"], key)
        old = previous_run.get(step["name"])
        done_before = (old is not None and old.get("state") == "done" and old.get("key") == key
                       and all(Path(p).exists() for p in step["outputs"]))
        if done_before and not redo_from_here:
            records.append(dict(old))
        else:
            redo_from_here = True  # this step and every later one must run
            records.append({"name": step["name"], "state": "waiting", "key": key})

    job = {"lectureId": lecture_id, "steps": records}

    def save():
        job["updatedAt"] = now()
        write_json_atomic(job_path, job)

    save()
    for record, step in zip(records, steps):
        if record["state"] == "done":
            print(f"[{step['name']}] already done, skipping")
            continue
        print(f"[{step['name']}] running")
        record.update(state="running", startedAt=now())
        record.pop("error", None)
        record.pop("finishedAt", None)
        save()
        try:
            step["action"]()
        except KeyboardInterrupt:
            record.update(state="failed", error="stopped with Ctrl+C", finishedAt=now())
            save()
            raise
        except Exception as e:
            record.update(state="failed", error=str(e) or type(e).__name__, finishedAt=now())
            save()
            raise
        record.update(state="done", finishedAt=now())
        save()
    return job


def lecture_steps(video, notes, lecture_id, settings, work_root=WORK_ROOT):
    """The real maker steps for one lecture."""
    folder = Path(work_root) / lecture_id
    t = settings.get("transcribe", {})
    s = settings.get("stills", {})

    print("Fingerprinting the input files...")
    video_fp = file_fingerprint(video)
    steps = [
        {
            "name": "transcribe",
            "parts": {"video": video_fp, "settings": t},
            "action": lambda: transcribe_video(video, lecture_id, t.get("model", "base"), t.get("language", ""),
                                               t.get("word_timestamps", True), work_root=work_root),
            "outputs": [folder / "transcript.json"],
        },
        {
            "name": "stills",
            "parts": {"video": video_fp, "settings": s},
            "action": lambda: extract_stills(video, lecture_id, s.get("interval_seconds", 2.0),
                                             s.get("change_threshold", 0.02), s.get("settle_samples", 3),
                                             s.get("max_gap_seconds", 0), work_root=work_root),
            "outputs": [folder / "stills.json"],
        },
    ]
    if notes:
        steps.append({
            "name": "notes",
            "parts": {"notes": file_fingerprint(notes)},
            "action": lambda: read_notes(notes, lecture_id, work_root=work_root),
            "outputs": [folder / "notes.json"],
        })
    steps.append({
        "name": "sources",
        "parts": {},
        "action": lambda: combine(lecture_id, work_root=work_root),
        "outputs": [folder / "sources.json"],
    })
    return steps


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m maker.run", description=__doc__.splitlines()[0])
    parser.add_argument("video", help="the lecture video file")
    parser.add_argument("--notes", help="the lecture notes, as a PDF")
    parser.add_argument("--id", help="lecture id for work/<id>/ (default: made from the video's file name)")
    args = parser.parse_args(argv)

    try:
        video = Path(args.video)
        if not video.is_file():
            raise MakerError(f"No such file: {video}")
        notes = Path(args.notes) if args.notes else None
        if notes and not notes.is_file():
            raise MakerError(f"No such file: {notes}")
        lecture_id = check_lecture_id(args.id or lecture_id_from_path(video))
        run_job(lecture_id, lecture_steps(video, notes, lecture_id, load_settings()))
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to carry on from this step.")
        return 130
    except MakerError as e:
        print(f"error: {e}\nFix the problem and run the same command again to carry on.")
        return 1
    print(f"All steps done. See {WORK_ROOT / lecture_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
