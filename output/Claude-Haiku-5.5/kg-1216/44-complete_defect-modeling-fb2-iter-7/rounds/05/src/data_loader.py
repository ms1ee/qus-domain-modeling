"""Loading of the Beijing Subway network dataset from ``subway_data.json``.

The dataset has the form::

    {"stations":    [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

Distances are expressed in meters.
"""

import json
import os

# Absolute path of the dataset file. It is resolved relative to this module so
# that the program works regardless of the current working directory.
DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid layout."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON dataset file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content of the file, with ``stations`` and
        ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON, or
            does not contain the expected top-level structure.
    """
    if path is None:
        path = DATA_FILE_PATH

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data must contain a list named '{key}'")
    return data
