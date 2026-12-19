"""Loading and saving of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` located next to this module, so the
path is valid no matter which working directory the program is started from.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset JSON file and return its content as a dict.

    Raises DataLoadError when the file is missing, not valid JSON, or lacks
    the top-level 'stations' / 'connections' keys.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise DataLoadError("subway data root must be a JSON object")
    if "stations" not in data or "connections" not in data:
        raise DataLoadError("subway data must contain 'stations' and 'connections'")
    if not isinstance(data["stations"], list) or not isinstance(data["connections"], list):
        raise DataLoadError("'stations' and 'connections' must be lists")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset dict back to a JSON file (used after data updates)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    return path
