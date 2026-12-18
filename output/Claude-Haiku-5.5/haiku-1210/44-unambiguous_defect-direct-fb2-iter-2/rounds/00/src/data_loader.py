"""Loading of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file.

    Returns:
        dict: The JSON content with at least the keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or has the wrong shape.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read data file: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")

    stations = data.get("stations", [])
    connections = data.get("connections", [])
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise DataLoadError("'stations' and 'connections' must be lists")

    data["stations"] = stations
    data["connections"] = connections
    return data
