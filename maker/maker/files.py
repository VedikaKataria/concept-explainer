"""Small file helpers shared by the maker steps."""

import hashlib
import json
from pathlib import Path


def write_json_atomic(path, data):
    """Write JSON so a crash never leaves half a file.

    The JSON goes to a temporary file first; only when it is completely written
    is it renamed to the real name. A rename is all-or-nothing, so the real file
    is either the old complete version or the new complete version.
    """
    path = Path(path)
    text = json.dumps(data, indent=2, ensure_ascii=False)  # fails before touching any file
    temp = path.with_name(path.stem + ".partial" + path.suffix)
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)
    return path


def file_fingerprint(path):
    """A short fingerprint of a file's bytes: it changes whenever the file changes."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()[:16]
