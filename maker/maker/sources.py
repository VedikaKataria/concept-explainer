"""Combine everything known about a lecture into one record, in small chunks.

Usage:
    python -m maker.sources lecture-id

Reads whichever of these exist in work/<lecture-id>/:
    transcript.json (from maker.transcribe), stills.json (maker.stills), notes.json (maker.notes)
and writes work/<lecture-id>/sources.json:
    sources: the video and the notes, with the ids a lesson's sourceRefs use
    chunks:  small pieces, each with an id, its text or image, and its time or page
"""

import argparse
import json
import re
import sys
from pathlib import Path

from maker.files import write_json_atomic
from maker.settings import WORK_ROOT
from maker.video import MakerError, check_lecture_id

TRANSCRIPT_MAX_WORDS = 40  # about two or three spoken sentences
TRANSCRIPT_MAX_SECONDS = 20  # so a link to the chunk lands close to the fact
NOTES_MAX_WORDS = 100


def format_time(seconds):
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def word_count(text):
    return len(text.split())


# --- packing into small chunks (pure, easy to test) ---

def pack_segments(segments, max_words=TRANSCRIPT_MAX_WORDS, max_seconds=TRANSCRIPT_MAX_SECONDS):
    """Group transcript segments, in order, into chunks of limited words and length."""
    groups, current = [], []
    for seg in segments:
        if current:
            words = sum(word_count(s["text"]) for s in current) + word_count(seg["text"])
            seconds = seg["end"] - current[0]["start"]
            if words > max_words or seconds > max_seconds:
                groups.append(current)
                current = []
        current.append(seg)
    if current:
        groups.append(current)
    return groups


def split_sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def pack_text(text, max_words=NOTES_MAX_WORDS):
    """Split text into pieces of at most max_words, breaking between sentences when possible."""
    pieces, current = [], []
    for sentence in split_sentences(text):
        words = sentence.split()
        if len(words) > max_words:  # a very long "sentence" (e.g. a list): cut it by words
            if current:
                pieces.append(" ".join(current))
                current = []
            for i in range(0, len(words), max_words):
                pieces.append(" ".join(words[i:i + max_words]))
            continue
        if len(current) + len(words) > max_words:
            pieces.append(" ".join(current))
            current = []
        current += words
    if current:
        pieces.append(" ".join(current))
    return pieces


# --- building the record ---

def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_sources(lecture_id, transcript=None, stills=None, notes=None):
    """Combine whichever inputs exist. Returns (record, warnings)."""
    sources, video_chunks, notes_chunks, warnings = [], [], [], []

    video_names = {d["video"] for d in (transcript, stills) if d}
    if len(video_names) > 1:
        warnings.append(f"transcript and stills come from different videos: {sorted(video_names)}")
    if video_names:
        name = sorted(video_names)[0]
        sources.append({"id": "video", "kind": "video", "title": Path(name).stem, "file": name})

    if transcript:
        for n, group in enumerate(pack_segments(transcript["segments"])):
            video_chunks.append({
                "id": f"transcript-{n:03d}",
                "sourceId": "video",
                "kind": "transcript",
                "start": group[0]["start"],
                "end": group[-1]["end"],
                "text": " ".join(s["text"] for s in group),
            })

    if stills:
        for still in stills["stills"]:
            video_chunks.append({
                "id": still["id"],
                "sourceId": "video",
                "kind": "still",
                "time": still["time"],
                "image": still["file"],
            })

    if notes:
        sources.append({"id": "notes", "kind": "notes", "title": Path(notes["file"]).stem, "file": notes["file"]})
        for page in notes["pages"]:
            for n, piece in enumerate(pack_text(page["text"]), start=1):
                notes_chunks.append({
                    "id": f"notes-p{page['page']}-{n}",
                    "sourceId": "notes",
                    "kind": "notes",
                    "page": page["page"],
                    "text": piece,
                })

    # Video chunks in the order they happen; a still comes before speech at the same time.
    video_chunks.sort(key=lambda c: (c.get("start", c.get("time")), c["kind"] != "still"))
    record = {"lectureId": lecture_id, "sources": sources, "chunks": video_chunks + notes_chunks}
    return record, warnings


def combine(lecture_id, work_root=WORK_ROOT):
    lecture_id = check_lecture_id(lecture_id)
    folder = Path(work_root) / lecture_id
    inputs = {name: folder / f"{name}.json" for name in ("transcript", "stills", "notes")}
    found = {name: read_json(path) for name, path in inputs.items() if path.exists()}
    if not found:
        raise MakerError(
            f"Nothing to combine in {folder}. Run maker.transcribe, maker.stills or maker.notes "
            f"with --id {lecture_id} first."
        )
    for name in inputs:
        if name not in found:
            print(f"note: no {name}.json yet, so no {name} chunks")

    record, warnings = build_sources(lecture_id, found.get("transcript"), found.get("stills"), found.get("notes"))
    for w in warnings:
        print(f"warning: {w}")

    out = write_json_atomic(folder / "sources.json", record)
    counts = {}
    for c in record["chunks"]:
        counts[c["kind"]] = counts.get(c["kind"], 0) + 1
    print(f"Saved {len(record['chunks'])} chunks ({', '.join(f'{v} {k}' for k, v in counts.items())}) to {out}")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m maker.sources", description=__doc__.splitlines()[0])
    parser.add_argument("lecture_id", help="the lecture id used for work/<id>/")
    args = parser.parse_args(argv)
    try:
        combine(args.lecture_id)
    except MakerError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
