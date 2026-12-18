"""Loading and saving of the Beijing Subway JSON data set.

The data file ``subway_data.json`` lives next to this module and is located
through ``DATA_FILE_PATH`` so that it can be found from any working directory.
"""

import json
import os


class DataError(Exception):
    """Raised when the subway data file is missing or malformed."""


_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")

_CONNECTION_KEYS = ("source", "dest", "distance", "line")


def _validate(data):
    """Check the top-level structure of the subway data dictionary."""
    if not isinstance(data, dict):
        raise DataError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataError(f"subway data field '{key}' must be a list")
    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or "name" not in station:
            raise DataError(f"station entry #{index} must be an object with a 'name'")
    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataError(f"connection entry #{index} must be an object")
        missing = [key for key in _CONNECTION_KEYS if key not in conn]
        if missing:
            raise DataError(
                f"connection entry #{index} is missing fields: {', '.join(missing)}"
            )


def load_subway_data(path=None):
    """Load the subway data set and return its JSON content as a dictionary.

    Args:
        path: optional path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict with the keys ``stations`` and ``connections``.

    Raises:
        DataError: if the file cannot be read, parsed, or is malformed.
    """
    file_path = path if path is not None else DATA_FILE_PATH
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"subway data file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"cannot read subway data file: {exc}") from exc
    _validate(data)
    return data


def save_subway_data(data, path=None):
    """Write a subway data dictionary to a JSON file.

    Args:
        data: dictionary in the same layout as the subway data file.
        path: destination path. Defaults to ``DATA_FILE_PATH``.
    """
    file_path = path if path is not None else DATA_FILE_PATH
    _validate(data)
    try:
        with open(file_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataError(f"cannot write subway data file: {exc}") from exc
