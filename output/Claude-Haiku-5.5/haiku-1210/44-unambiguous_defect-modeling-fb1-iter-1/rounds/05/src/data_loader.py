"""Loading and saving of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module. Its schema is::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""
import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
DATA_ENCODING = "utf-8"
REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the dataset cannot be read, parsed or has the wrong shape."""


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset and return its JSON content as a dict.

    Args:
        path: Location of the JSON file. Defaults to the bundled dataset.

    Returns:
        dict with the keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: if the file is missing, not valid JSON or malformed.
    """
    try:
        with open(path, "r", encoding=DATA_ENCODING) as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Subway data is missing the list '{key}'")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write a dataset dict back to a JSON file.

    Args:
        data: dict following the dataset schema.
        path: destination file path.

    Raises:
        DataLoadError: if the file cannot be written.
    """
    try:
        with open(path, "w", encoding=DATA_ENCODING) as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc
