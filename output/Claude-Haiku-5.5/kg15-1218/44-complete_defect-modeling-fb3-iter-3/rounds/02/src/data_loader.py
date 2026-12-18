"""Loading and saving of the Beijing Subway dataset (subway_data.json).

The data file lives next to this module, so the path is valid no matter
which directory the program is started from.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Top-level keys every dataset file must provide.
REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        json.JSONDecodeError: if the file is not valid JSON.
        ValueError: if the JSON content does not have the expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError(f"Subway data file '{path}' must contain a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data:
            raise ValueError(f"Subway data file '{path}' is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise ValueError(f"Section '{key}' in '{path}' must be a list")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Persist the dataset dictionary back to a JSON file."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
