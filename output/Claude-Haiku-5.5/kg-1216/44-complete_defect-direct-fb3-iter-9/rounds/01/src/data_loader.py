"""Loading and saving of the Beijing Subway network dataset (subway_data.json)."""

from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _validate_structure(data: object, path: str) -> None:
    """Check that the loaded JSON has the expected top-level structure.

    Raises:
        ValueError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top-level JSON value must be an object")

    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"{path}: missing or invalid list '{key}'")

    for idx, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or "name" not in station:
            raise ValueError(f"{path}: station #{idx + 1} must contain a 'name'")

    required_keys = ("source", "dest", "distance", "line")
    for idx, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise ValueError(f"{path}: connection #{idx + 1} must be an object")
        missing = [k for k in required_keys if k not in conn]
        if missing:
            raise ValueError(
                f"{path}: connection #{idx + 1} is missing fields {', '.join(missing)}"
            )


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and validate the subway dataset.

    Args:
        path: path of the JSON file (defaults to src/subway_data.json).

    Returns:
        The JSON content as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is invalid or does not match the schema.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    _validate_structure(data, path)
    return data


def save_subway_data(data: dict, path: str = DATA_FILE_PATH) -> None:
    """Write the dataset back to a JSON file (UTF-8, pretty-printed)."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
