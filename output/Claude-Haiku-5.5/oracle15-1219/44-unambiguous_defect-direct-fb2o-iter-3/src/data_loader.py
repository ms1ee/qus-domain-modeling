"""Loading utilities for the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module. Its schema is::

    {"stations":    [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

``distance`` is expressed in meters.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or parsed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset.

    Args:
        path: path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: the parsed JSON content.

    Raises:
        DataLoadError: if the file is missing, unreadable, or not a JSON object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object with 'stations' and 'connections'.")
    return data
