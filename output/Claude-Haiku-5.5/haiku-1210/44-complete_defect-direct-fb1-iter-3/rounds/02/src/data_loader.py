"""Loading of the Beijing Subway raw dataset (subway_data.json).

The data file lives next to this module, so the path is valid no matter
which directory the program is started from.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content as a dict.

    Args:
        path: Path of the JSON file to read. Defaults to DATA_FILE_PATH.

    Returns:
        dict with the keys "stations" and "connections".

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON or has an invalid structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Subway data file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data must contain a list under key '{key}'")
    return data
