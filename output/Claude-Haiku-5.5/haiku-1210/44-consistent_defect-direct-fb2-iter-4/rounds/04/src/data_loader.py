"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The dataset has the following shape::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

``distance`` is expressed in meters.
"""

import json
import os

# Absolute path of the bundled dataset; valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content as a dictionary.

    Args:
        path: path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict with the keys ``stations`` and ``connections`` (missing keys are
        filled with empty lists).

    Raises:
        DataLoadError: if the file is missing, not valid JSON, or not a JSON object.
    """
    if path is None:
        path = DATA_FILE_PATH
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
        raise DataLoadError("Subway data must be a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data
