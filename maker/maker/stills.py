"""Save a picture each time the slide or board clearly changes.

Usage:
    python -m maker.stills path/to/lecture.mp4 [--id lecture-id] [--threshold 0.02]
                                                [--interval 2] [--max-gap 0]

How it decides:
  - ffmpeg gives us one frame every few seconds, shrunk to a tiny grey picture.
  - Two pictures are compared by the share of pixels that changed noticeably.
  - A still is saved when the picture has clearly changed from every still
    saved so far AND has settled: several frames in a row look alike.
    A lecturer walking past changes the picture but never settles, so no still.
  - A board that fills slowly gets a new still once enough of it has changed.
    For smaller changes, max_gap_seconds saves a settled frame after that long
    if anything changed at all. 0 turns this off.

Writes work/<lecture-id>/stills/still-NNN.jpg and work/<lecture-id>/stills.json.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from maker.files import write_json_atomic
from maker.settings import WORK_ROOT, load_settings
from maker.video import MakerError, check_lecture_id, check_tools, lecture_id_from_path, run, video_duration

SMALL_W, SMALL_H = 160, 90  # size of the pictures we compare (big enough to keep text strokes)
PIXEL_DELTA = 30  # a pixel "changed" if its grey level moved by more than this (0-255)
BLANK_BELOW = 4.0  # a frame this flat (std of grey levels) is blank, e.g. black
GAP_MIN_CHANGE = 0.005  # with max_gap: any change this big (0.5%) is worth a still, e.g. one chalk line


# --- comparing pictures (pure, easy to test) ---

def frame_difference(a, b):
    """Share of pixels (0.0 to 1.0) that changed noticeably between two grey frames."""
    changed = np.abs(a.astype(np.int16) - b.astype(np.int16)) > PIXEL_DELTA
    return float(changed.mean())


def is_blank(frame):
    return float(frame.std()) < BLANK_BELOW


def choose_stills(frames, change_threshold=0.02, settle_samples=3, max_gap_seconds=0, minor_change=GAP_MIN_CHANGE):
    """Decide which frames to keep.

    frames: (time_in_seconds, small_grey_frame) pairs, in order.
    Returns a list of dicts: time (when the picture appeared), frame_time (the
    settled frame to save), change (difference from the closest earlier still).
    """
    saved = []  # (time, frame) of stills kept so far
    chosen = []
    since_last = []  # (time, frame) seen since the last still, to date the next one
    run_length, prev = 0, None

    for t, frame in frames:
        since_last.append((t, frame))
        # How long has the picture stayed the same?
        if prev is not None and frame_difference(frame, prev) < change_threshold / 2:
            run_length += 1
        else:
            run_length = 1
        prev = frame

        if run_length < settle_samples or is_blank(frame):
            continue  # still moving, or nothing to see

        if not saved:
            change = 1.0
        else:
            # Compare with every still so far, so going back to an earlier slide,
            # or a lecturer leaving, does not save a near copy.
            change = min(frame_difference(frame, f) for _, f in saved)
        last_time = saved[-1][0] if saved else None

        clearly_new = change >= change_threshold
        gap_due = (max_gap_seconds and last_time is not None
                   and t - last_time >= max_gap_seconds and change >= minor_change)

        if clearly_new or gap_due:
            if clearly_new:
                # The first frame since the last still that already showed this
                # picture, so a lecturer walking past does not make it look later.
                appeared = next(ts for ts, f in since_last if frame_difference(f, frame) < change_threshold / 2)
            else:
                # A small change: the first frame that differed from the last still.
                appeared = next(ts for ts, f in since_last if frame_difference(f, saved[-1][1]) >= minor_change)
            since_last = []
            saved.append((t, frame))
            chosen.append({"time": round(appeared, 2), "frame_time": round(t, 2), "change": round(change, 3)})
    return chosen


# --- reading frames with ffmpeg ---

def sample_frames(video, interval):
    """Yield (time, tiny grey frame) every `interval` seconds of the video."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-an",
           "-vf", f"fps=1/{interval},scale={SMALL_W}:{SMALL_H}:flags=area,format=gray",
           "-f", "rawvideo", "-"]
    size = SMALL_W * SMALL_H
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        n = 0
        while True:
            data = proc.stdout.read(size)
            if len(data) < size:
                break
            yield n * interval, np.frombuffer(data, dtype=np.uint8).reshape(SMALL_H, SMALL_W)
            n += 1
        proc.stdout.close()
        error = proc.stderr.read().decode("utf-8", "replace").strip()
        if proc.wait() != 0:
            raise MakerError(f"ffmpeg could not read the video: {error[-300:]}")


def save_full_frame(video, seconds, path):
    """Save the frame at `seconds` at full size as a JPEG."""
    result = run(["ffmpeg", "-y", "-v", "error", "-ss", f"{seconds:.2f}", "-i", str(video),
                  "-frames:v", "1", "-q:v", "3", str(path)])
    if result.returncode != 0 or not path.exists():
        raise MakerError(f"ffmpeg could not save the frame at {seconds}s: {result.stderr.strip()[-300:]}")


# --- the whole command ---

def extract_stills(video, lecture_id=None, interval=2.0, change_threshold=0.02, settle_samples=3,
                   max_gap_seconds=0, work_root=WORK_ROOT):
    video = Path(video)
    if not video.is_file():
        raise MakerError(f"No such file: {video}")
    lecture_id = check_lecture_id(lecture_id or lecture_id_from_path(video))
    if interval <= 0:
        raise MakerError("interval must be more than 0 seconds")
    if not 0 < change_threshold < 1:
        raise MakerError("threshold must be between 0 and 1, e.g. 0.02 for 2% of the picture")
    check_tools()

    duration = video_duration(video)
    print(f"Looking at {video.name} every {interval:g}s"
          + (f" ({duration / 60:.1f} minutes of video)..." if duration else "..."))

    def frames_with_progress():
        next_report = 300
        for t, frame in sample_frames(video, interval):
            if t >= next_report:
                print(f"    {t / 60:.0f} min checked")
                next_report += 300
            yield t, frame

    chosen = choose_stills(frames_with_progress(), change_threshold, settle_samples, max_gap_seconds)
    if not chosen:
        # For example an animated background. The speech can still support a lesson.
        print("warning: the picture is blank or never stops moving, so no stills were saved.")

    out_dir = Path(work_root) / lecture_id
    stills_dir = out_dir / "stills"
    stills_dir.mkdir(parents=True, exist_ok=True)
    for old in stills_dir.glob("still-*.jpg"):
        old.unlink()  # our own files from an earlier run

    stills = []
    for n, c in enumerate(chosen):
        file = stills_dir / f"still-{n:03d}.jpg"
        save_full_frame(video, c["frame_time"], file)
        stills.append({"id": f"still-{n:03d}", "time": c["time"],
                       "file": f"stills/{file.name}", "change": c["change"]})

    record = {
        "lectureId": lecture_id,
        "video": video.name,
        "settings": {"interval": interval, "changeThreshold": change_threshold,
                     "settleSamples": settle_samples, "maxGapSeconds": max_gap_seconds},
        "stills": stills,
    }
    out = write_json_atomic(out_dir / "stills.json", record)
    print(f"Saved {len(stills)} stills to {stills_dir}")
    return out


def main(argv=None):
    settings = load_settings().get("stills", {})
    parser = argparse.ArgumentParser(prog="python -m maker.stills", description=__doc__.splitlines()[0])
    parser.add_argument("video", help="the lecture video file")
    parser.add_argument("--id", help="lecture id for work/<id>/ (default: made from the file name)")
    parser.add_argument("--interval", type=float, default=settings.get("interval_seconds", 2.0),
                        help="seconds between frames looked at")
    parser.add_argument("--threshold", type=float, default=settings.get("change_threshold", 0.02),
                        help="share of the picture that must change for a new still, 0 to 1")
    parser.add_argument("--max-gap", type=float, default=settings.get("max_gap_seconds", 0),
                        help="for boards: save a settled frame after this many seconds; 0 = off")
    args = parser.parse_args(argv)

    try:
        extract_stills(args.video, args.id, args.interval, args.threshold,
                       settings.get("settle_samples", 3), args.max_gap)
    except MakerError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
