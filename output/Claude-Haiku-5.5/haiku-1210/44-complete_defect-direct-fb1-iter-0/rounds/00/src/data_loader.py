"""
Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module. The
path is resolved relative to this file so that the program works from any
current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _validate_structure(data):
    """Check that the loaded JSON has the expected top-level structure.

    Raises:
        ValueError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("subway data must contain a 'connections' list")
    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise ValueError(f"station entry #{index} must have a string 'name'")
        if not isinstance(station.get("lines", []), list):
            raise ValueError(f"station entry #{index} 'lines' must be a list")
    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise ValueError(f"connection entry #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise ValueError(f"connection entry #{index} must have a string '{key}'")
        if not isinstance(conn.get("distance"), int) or isinstance(conn.get("distance"), bool):
            raise ValueError(f"connection entry #{index} must have an integer 'distance'")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset.

    Args:
        path: path of the JSON file (defaults to ``DATA_FILE_PATH``).

    Returns:
        dict: the JSON content with keys ``stations`` and ``connections``.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or does not match the schema.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    _validate_structure(data)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Persist the dataset back to a JSON file.

    Args:
        data: dataset dictionary with ``stations`` and ``connections``.
        path: destination file path.

    Raises:
        OSError: if the file cannot be written.
    """
    _validate_structure(data)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
