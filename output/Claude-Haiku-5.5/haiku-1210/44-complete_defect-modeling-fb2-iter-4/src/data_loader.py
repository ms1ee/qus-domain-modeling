"""Loading and saving of the Beijing Subway dataset file.

The dataset has the form:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""
import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

_REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path):
    """Load the subway dataset from ``path`` and return its JSON content as a dict.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or lacks required sections.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"subway data file '{path}' must contain a JSON object")
    for key in _REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data file '{path}' is missing list field '{key}'")
    return data


def save_subway_data(data, path):
    """Write the dataset dict to ``path`` as formatted UTF-8 JSON."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
