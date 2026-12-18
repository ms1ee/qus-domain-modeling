"""Loading and saving of the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` next to this module and has the
structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_SRC_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid layout."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content of the file.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or lacks the
            required ``stations`` / ``connections`` lists.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("subway data root must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("subway data must contain a 'connections' list")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary in the layout described in this module.
        path: Destination file path. Defaults to ``DATA_FILE_PATH``.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"cannot write subway data file: {exc}") from exc
