"""Loading and saving of the Beijing Subway data file.

The data file has the structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network JSON file and return its content as a dict.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or does not have the expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if (not isinstance(data, dict)
            or not isinstance(data.get("stations"), list)
            or not isinstance(data.get("connections"), list)):
        raise ValueError(
            "subway data must be an object with 'stations' and 'connections' lists"
        )
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the subway network dict back to a JSON file (used after data updates)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
