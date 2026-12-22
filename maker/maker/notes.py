"""Read a PDF of lecture notes, page by page.

Usage:
    python -m maker.notes path/to/notes.pdf --id lecture-id

Saves work/<lecture-id>/notes.json with the text of every page, and warns
about pages with no readable text (a scanned image or a diagram only).
"""

import argparse
import re
import sys
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from maker.files import write_json_atomic
from maker.settings import WORK_ROOT
from maker.video import MakerError, check_lecture_id, lecture_id_from_path

MIN_LETTERS = 15  # a page with fewer letters than this has no readable text


def clean_text(text):
    """Join the lines of a PDF page into plain running text."""
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # words split across lines: "sea-\nrch"
    return re.sub(r"\s+", " ", text).strip()


def is_readable(text):
    return sum(ch.isalpha() for ch in text) >= MIN_LETTERS


def read_pages(pdf):
    """Return [(page_number, text)], numbered from 1 like a PDF viewer."""
    try:
        reader = PdfReader(str(pdf))
        if reader.is_encrypted:
            raise MakerError(f"{pdf.name} is password-protected. Save an unprotected copy and try again.")
        return [(n, clean_text(page.extract_text() or "")) for n, page in enumerate(reader.pages, start=1)]
    except PdfReadError as e:
        raise MakerError(f"{pdf.name} could not be read as a PDF: {e}")


def read_notes(pdf, lecture_id=None, work_root=WORK_ROOT):
    pdf = Path(pdf)
    if not pdf.is_file():
        raise MakerError(f"No such file: {pdf}")
    lecture_id = check_lecture_id(lecture_id or lecture_id_from_path(pdf))

    pages = read_pages(pdf)
    if not pages:
        raise MakerError(f"{pdf.name} has no pages.")
    unreadable = [n for n, text in pages if not is_readable(text)]
    for n in unreadable:
        print(f"warning: page {n} has no readable text (a scanned image or a diagram?). It is left out.")
    if len(unreadable) == len(pages):
        raise MakerError(
            f"No page of {pdf.name} has readable text. If it is scanned, it needs OCR "
            "(text recognition) first, for example by exporting it from a scanner app as a searchable PDF."
        )

    record = {
        "lectureId": lecture_id,
        "file": pdf.name,
        "pageCount": len(pages),
        "unreadablePages": unreadable,
        "pages": [{"page": n, "text": text} for n, text in pages if n not in unreadable],
    }
    out_dir = Path(work_root) / lecture_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out = write_json_atomic(out_dir / "notes.json", record)
    print(f"Read {len(pages) - len(unreadable)} of {len(pages)} pages into {out}")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m maker.notes", description=__doc__.splitlines()[0])
    parser.add_argument("pdf", help="the notes, as a PDF")
    parser.add_argument("--id", help="lecture id for work/<id>/ (use the same id as the video)")
    args = parser.parse_args(argv)
    try:
        read_notes(args.pdf, args.id)
    except MakerError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
