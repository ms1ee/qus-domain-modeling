"""Loading and saving of the Beijing Subway network data file.

The data file ``subway_data.json`` lives next to this module, so the
default path is valid no matter which directory the program is started from.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway data file and return its JSON content as a dict.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the file is not valid JSON or has an invalid structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("Subway data must contain a 'connections' list")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the subway data dict back to a JSON file (UTF-8, pretty-printed)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
