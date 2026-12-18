"""Data loading utilities for the Beijing Subway network.

The subway network is stored in ``subway_data.json`` located next to this
module. ``DATA_FILE_PATH`` is resolved relative to this file so the program
works from any working directory.
"""
from __future__ import annotations

import json
import os

DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway data file cannot be read or is malformed."""


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway data file.

    Args:
        path: Path to the JSON data file.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, unreadable, or not valid JSON.
    """
    if not os.path.isfile(path):
        raise DataLoadError(f"Subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise DataLoadError(f"Failed to read subway data file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise DataLoadError("Subway data file must contain a JSON object at the top level")
    return data
