"""Loading of the Beijing Subway network dataset (subway_data.json)."""
from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to the bundled dataset.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``stations`` and ``connections`` (missing keys default to empty lists).

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is malformed or has the wrong structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    for key in ("stations", "connections"):
        value = data.setdefault(key, [])
        if not isinstance(value, list):
            raise ValueError(f"Subway data field '{key}' must be a list")
    return data
