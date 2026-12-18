"""Data loading utilities for the Beijing Subway dataset.

The dataset is stored in ``subway_data.json`` next to this module, so the
path resolves correctly no matter which working directory the program is
started from.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset is missing, unreadable or malformed."""


def _validate_structure(data):
    """Check the top-level structure of the dataset.

    Detailed semantic checks (distances, references, coverage) are performed
    by the integrity check in ``data_manager``.
    """
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")

    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"subway data must contain a list named '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"station entry #{index} has no valid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
            raise DataLoadError(f"station '{station['name']}' has invalid 'lines'")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connection entry #{index} is not an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"connection entry #{index} has no valid '{key}'")
        if "distance" not in conn:
            raise DataLoadError(f"connection entry #{index} has no 'distance'")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content with ``stations`` and ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not follow the expected structure.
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

    _validate_structure(data)
    return data
