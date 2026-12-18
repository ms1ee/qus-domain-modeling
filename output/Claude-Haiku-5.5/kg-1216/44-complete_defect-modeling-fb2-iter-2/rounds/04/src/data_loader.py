"""
Data loading utilities for the Beijing Subway network.

Provides the default path of the bundled ``subway_data.json`` file (resolved
relative to this module so it works from any working directory) and helpers
to load and save the JSON content.
"""

from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, independent of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load the subway network JSON file and return its content as a dict.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or lacks required top-level keys.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data root must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"Subway data is missing required key '{key}'")
        if not isinstance(data[key], list):
            raise ValueError(f"Subway data key '{key}' must be a list")
    return data


def save_subway_data(data: dict, path: str = DATA_FILE_PATH) -> None:
    """Write the subway network dictionary back to a JSON file."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
