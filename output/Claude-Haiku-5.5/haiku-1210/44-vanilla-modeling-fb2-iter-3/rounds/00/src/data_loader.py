"""Loading of the raw Beijing Subway dataset from subway_data.json.

The dataset has the structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

# Absolute path of src/subway_data.json; valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load and minimally validate the subway dataset.

    Args:
        path: path of the JSON file to load.

    Returns:
        dict: the JSON content of the file.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or lacks the required top-level keys.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed JSON in '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data is missing the list '{key}'")
    return data
