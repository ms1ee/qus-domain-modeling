"""Loading and saving of the Beijing Subway network data file (subway_data.json).

The data file is located relative to this module, so the program can be
started from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway data file cannot be read or has a wrong structure."""


def _validate_structure(data):
    """Check that the loaded data has the top-level structure the system expects.

    Args:
        data: The object produced by parsing the JSON file.

    Raises:
        DataLoadError: If the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Missing or invalid '{key}' list in subway data")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network data from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to src/subway_data.json.

    Returns:
        dict: The JSON content with keys 'stations' and 'connections'.

    Raises:
        DataLoadError: If the file is missing, unreadable, or malformed.
    """
    target = path if path is not None else DATA_FILE_PATH
    try:
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {target}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc
    _validate_structure(data)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write subway network data to a JSON file.

    Args:
        data: A dict with 'stations' and 'connections' lists.
        path: Destination file path.

    Raises:
        DataLoadError: If the data is malformed or the file cannot be written.
    """
    target = path if path is not None else DATA_FILE_PATH
    _validate_structure(data)
    try:
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc
