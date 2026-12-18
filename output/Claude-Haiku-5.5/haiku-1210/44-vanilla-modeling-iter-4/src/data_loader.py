"""Loads the Beijing Subway dataset from the JSON data file.

The data file ``subway_data.json`` lives next to this module, so the default
path is valid regardless of the current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON data file.

    Returns:
        dict: The parsed JSON content with at least the keys
        ``stations`` (list) and ``connections`` (list).

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or has an invalid structure.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"Subway data is missing list field '{key}'")
    return data
