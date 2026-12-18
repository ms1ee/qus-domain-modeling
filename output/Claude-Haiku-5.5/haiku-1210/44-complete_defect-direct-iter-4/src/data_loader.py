"""Loading of the Beijing Subway data file (src/subway_data.json)."""

from __future__ import annotations

import json
import os

# Absolute path of the data file, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway data file.

    Args:
        path: Path to the JSON data file.

    Returns:
        A dict with the keys "stations" and "connections".

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or has an unexpected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations", []), list):
        raise ValueError("'stations' must be a JSON array")
    if not isinstance(data.get("connections", []), list):
        raise ValueError("'connections' must be a JSON array")
    return data
