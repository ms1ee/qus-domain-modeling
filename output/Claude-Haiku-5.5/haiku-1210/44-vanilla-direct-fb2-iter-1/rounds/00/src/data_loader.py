"""Loading and saving of the Beijing Subway dataset (subway_data.json)."""
import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load the subway dataset and return its JSON content as a dict.

    Expected structure:
        {"stations": [{"name": str, "lines": [str]}],
         "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"Subway data is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise ValueError(f"Subway data section '{key}' must be a list")
    return data


def save_subway_data(data, path):
    """Write the dataset dict to a JSON file (UTF-8, human readable)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
