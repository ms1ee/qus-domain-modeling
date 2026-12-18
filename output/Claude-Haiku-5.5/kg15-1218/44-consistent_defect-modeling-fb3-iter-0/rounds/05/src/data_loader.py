"""Loading of the Beijing Subway network dataset from the JSON data file."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path):
    """Load the subway dataset from the given JSON file.

    Args:
        path: path of the JSON file to read.

    Returns:
        dict: the parsed JSON content with 'stations' and 'connections' lists.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON content does not have the expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise ValueError("Subway data must contain 'stations' and 'connections' lists")

    for station in stations:
        if not isinstance(station, dict) or "name" not in station:
            raise ValueError("Every station entry must be an object with a 'name'")

    for conn in connections:
        if not isinstance(conn, dict) or not all(
            key in conn for key in ("source", "dest", "distance", "line")
        ):
            raise ValueError(
                "Every connection must contain 'source', 'dest', 'distance' and 'line'"
            )

    return data
