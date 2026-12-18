"""Loading of the raw Beijing Subway dataset from the JSON data file."""
from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the current working directory.
DATA_FILE_PATH: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str) -> dict:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The decoded JSON content as a dictionary with 'stations' and 'connections' lists.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks the required structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError(f"Subway data file '{path}' must contain a JSON object")

    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"Subway data file '{path}' is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise ValueError(f"Section '{key}' in '{path}' must be a list")

    return data
