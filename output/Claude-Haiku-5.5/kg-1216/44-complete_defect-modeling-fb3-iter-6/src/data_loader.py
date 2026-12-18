"""Loading and saving of the Beijing Subway data file (subway_data.json)."""

from __future__ import annotations

import json
import os
from typing import Any

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str | os.PathLike = DATA_FILE_PATH) -> dict:
    """Load the subway dataset and return its JSON content as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the content is not valid JSON or not a JSON object.
    """
    with open(os.fspath(path), "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"subway data in '{path}' must be a JSON object")
    return data


def save_subway_data(data: dict[str, Any], path: str | os.PathLike = DATA_FILE_PATH) -> None:
    """Write the subway dataset back to a JSON file (UTF-8, pretty printed)."""
    with open(os.fspath(path), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
