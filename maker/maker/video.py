"""Pieces shared by the maker commands that read a video."""

import re
import shutil
import subprocess
from pathlib import Path

ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class MakerError(Exception):
    """A problem the person can fix. The message says what to do."""


def lecture_id_from_path(path):
    """'Lecture 3 - Binary Search.mp4' -> 'lecture-3-binary-search'."""
    slug = re.sub(r"[^a-z0-9]+", "-", Path(path).stem.lower()).strip("-")
    return slug or "lecture"


def check_lecture_id(lecture_id):
    if not ID_PATTERN.match(lecture_id):
        raise MakerError(f"'{lecture_id}' is not a valid lecture id: use lower-case letters, digits and hyphens.")
    return lecture_id


def run(cmd):
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")


def check_tools(which=shutil.which):
    missing = [tool for tool in ("ffmpeg", "ffprobe") if not which(tool)]
    if missing:
        raise MakerError(
            f"{' and '.join(missing)} not found. ffmpeg is needed to read videos.\n"
            "  Install it, then open a new terminal:\n"
            "    Windows: winget install --id Gyan.FFmpeg -e\n"
            "    macOS:   brew install ffmpeg\n"
            "    Linux:   sudo apt install ffmpeg"
        )


def video_duration(video):
    """Length of the video in seconds, or None if ffprobe cannot tell."""
    result = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                  "-of", "default=noprint_wrappers=1:nokey=1", str(video)])
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None
