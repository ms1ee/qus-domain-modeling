"""Loading and saving of the Beijing Subway network dataset (subway_data.json).

The data file is located relative to this module, so the program works
regardless of the current working directory.
"""

import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has a wrong structure."""


def validate_structure(data):
    """Check the top-level structure of the dataset.

    The dataset must be a dictionary containing the list keys
    'stations' and 'connections'.

    Returns the same data object when valid, otherwise raises DataLoadError.
    """
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"subway data must contain a list under key '{key}'")
    return data


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: path to the JSON file (defaults to DATA_FILE_PATH).

    Returns:
        dict with keys 'stations' and 'connections'.

    Raises:
        DataLoadError: if the file is missing, unreadable, not valid JSON,
            or has an invalid structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise DataLoadError(f"data file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"data file is not valid JSON ({path}): {exc}") from None
    except OSError as exc:
        raise DataLoadError(f"cannot read data file ({path}): {exc}") from None
    return validate_structure(data)


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset back to a JSON file atomically.

    The data is first written to a temporary file which then replaces the
    target, so a failed write never corrupts the existing dataset.

    Raises:
        DataLoadError: if the data is invalid or cannot be written.
    """
    validate_structure(data)
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except OSError as exc:
        raise DataLoadError(f"cannot write data file ({path}): {exc}") from None
