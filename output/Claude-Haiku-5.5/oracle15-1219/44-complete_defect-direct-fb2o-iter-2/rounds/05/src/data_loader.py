"""Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module, so
``DATA_FILE_PATH`` is resolved from the module location and works from any
current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file.

    Returns:
        dict: The JSON content, with keys ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks the required structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)  # json.JSONDecodeError is a ValueError subclass

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"Subway data is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise ValueError(f"Subway data section '{key}' must be a list")
    return data
