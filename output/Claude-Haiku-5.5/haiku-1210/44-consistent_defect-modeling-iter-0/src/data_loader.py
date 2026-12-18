"""Loading and saving of the Beijing Subway network data file.

The data file (subway_data.json) lives next to this module, so the default
path is valid no matter which working directory the program is started from.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the subway data file cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network data file and return its JSON content as a dict.

    Args:
        path: Path to the JSON data file.

    Returns:
        dict with the keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or lacks required keys.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data root must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data:
            raise DataLoadError(f"Subway data is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise DataLoadError(f"Subway data section '{key}' must be a list")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the network data dict back to a JSON file.

    Args:
        data: dict with "stations" and "connections" lists.
        path: Destination file path.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
