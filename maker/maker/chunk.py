"""Print a chunk and exactly where it came from.

Usage:
    python -m maker.chunk lecture-id chunk-id     # one chunk
    python -m maker.chunk lecture-id              # list all chunk ids
"""

import argparse
import difflib
import json
import sys
import textwrap
from pathlib import Path

from maker.settings import WORK_ROOT
from maker.sources import format_time
from maker.video import MakerError, check_lecture_id


def load_record(lecture_id, work_root=WORK_ROOT):
    path = Path(work_root) / check_lecture_id(lecture_id) / "sources.json"
    if not path.exists():
        raise MakerError(f"No {path}. Run: python -m maker.sources {lecture_id}")
    with open(path, encoding="utf-8") as f:
        return json.load(f), path.parent


def where(chunk, sources):
    """One line saying where a chunk came from."""
    source = sources.get(chunk["sourceId"], {})
    file = source.get("file", chunk["sourceId"])
    if chunk["kind"] == "transcript":
        return f'video "{file}", {format_time(chunk["start"])} to {format_time(chunk["end"])} (spoken)'
    if chunk["kind"] == "still":
        return f'video "{file}", picture at {format_time(chunk["time"])}'
    return f'notes "{file}", page {chunk["page"]}'


def describe(chunk, record, folder):
    sources = {s["id"]: s for s in record["sources"]}
    lines = [f"{chunk['id']}", f"from: {where(chunk, sources)}"]
    if "image" in chunk:
        lines.append(f"image: {(folder / chunk['image']).resolve()}")
    if "text" in chunk:
        lines += ["", textwrap.fill(chunk["text"], width=88)]
    return "\n".join(lines)


def find_chunk(record, chunk_id):
    for chunk in record["chunks"]:
        if chunk["id"] == chunk_id:
            return chunk
    ids = [c["id"] for c in record["chunks"]]
    close = difflib.get_close_matches(chunk_id, ids, n=3)
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise MakerError(f"No chunk called '{chunk_id}'.{hint}")


def list_chunks(record):
    sources = {s["id"]: s for s in record["sources"]}
    rows = []
    for c in record["chunks"]:
        preview = c.get("text", c.get("image", ""))
        preview = preview if len(preview) <= 50 else preview[:47] + "..."
        rows.append(f"{c['id']:<16} {where(c, sources):<52} {preview}")
    return "\n".join(rows)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # never crash on an unusual character
    parser = argparse.ArgumentParser(prog="python -m maker.chunk", description=__doc__.splitlines()[0])
    parser.add_argument("lecture_id")
    parser.add_argument("chunk_id", nargs="?", help="leave out to list every chunk")
    args = parser.parse_args(argv)
    try:
        record, folder = load_record(args.lecture_id)
        if args.chunk_id:
            print(describe(find_chunk(record, args.chunk_id), record, folder))
        else:
            print(list_chunks(record))
    except MakerError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
