"""Loads the Beijing Subway network dataset from the bundled JSON file.

The data file lives next to this module, so the loader works from any
current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON data file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content, with at least the keys "stations" and
        "connections" (both lists).

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content does not have the expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data is missing the '{key}' list")

    return data
