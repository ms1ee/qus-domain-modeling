"""Loading of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module, so the path
is valid regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _validate_structure(data):
    """Check that the loaded JSON has the expected top-level structure.

    Raises:
        ValueError: If the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise ValueError("Subway data must contain a 'stations' list")
    if not isinstance(connections, list):
        raise ValueError("Subway data must contain a 'connections' list")
    for index, station in enumerate(stations):
        if not isinstance(station, dict) or "name" not in station:
            raise ValueError(f"Station entry #{index} is missing a 'name' field")
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise ValueError(f"Connection entry #{index} is not an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise ValueError(f"Connection entry #{index} is missing '{key}'")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file.

    Returns:
        dict: The JSON content with keys 'stations' and 'connections'.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not valid JSON or has an invalid structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Subway data file is not valid JSON: {exc}") from exc
    _validate_structure(data)
    return data
