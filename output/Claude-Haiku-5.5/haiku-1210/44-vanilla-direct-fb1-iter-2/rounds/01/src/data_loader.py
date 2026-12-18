"""Loading of the Beijing Subway network dataset (subway_data.json)."""
import json
import os

# Absolute path of the dataset, valid no matter which directory the program is started from.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content as a dict.

    Expected layout:
        {"stations": [{"name": str, "lines": [str]}],
         "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

    Raises OSError if the file cannot be read and ValueError if the JSON is invalid
    or does not describe a JSON object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"subway data file '{path}' must contain a JSON object")
    return data
