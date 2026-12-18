"""Loading of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(_SRC_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset JSON file and return its content as a dict.

    Args:
        path: path of the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict with the keys "stations" (list) and "connections" (list).

    Raises:
        DataLoadError: if the file is missing, not valid JSON, or malformed.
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
        raise DataLoadError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("subway data must contain a 'connections' list")
    return data
