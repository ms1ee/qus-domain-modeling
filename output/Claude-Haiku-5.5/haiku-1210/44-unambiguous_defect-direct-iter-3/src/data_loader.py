"""Loading and structural validation of the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module, so it can be
located from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset is missing, unreadable or malformed."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``stations`` and ``connections``.

    Raises:
        DataLoadError: If the file cannot be read, is not valid JSON, or
            does not match the expected structure.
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
    validate_subway_data(data)
    return data


def validate_subway_data(data) -> None:
    """Check that a parsed dataset has the structure the system relies on.

    Raises:
        DataLoadError: If the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("'stations' must be a list")
    if not isinstance(connections, list):
        raise DataLoadError("'connections' must be a list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict) or not station.get("name"):
            raise DataLoadError(f"station entry #{index} has no 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list):
            raise DataLoadError(f"station '{station.get('name')}' has invalid 'lines'")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connection entry #{index} must be an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise DataLoadError(f"connection #{index} is missing '{key}'")
