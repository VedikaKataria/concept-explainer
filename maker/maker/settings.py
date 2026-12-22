"""Paths and settings shared by the maker commands."""

import tomllib
from pathlib import Path

MAKER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = MAKER_DIR.parent
WORK_ROOT = REPO_ROOT / "work"  # kept out of git
SETTINGS_PATH = MAKER_DIR / "settings.toml"


def load_settings(path=SETTINGS_PATH):
    with open(path, "rb") as f:
        return tomllib.load(f)
