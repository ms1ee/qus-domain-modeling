"""Loading of the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` located next to this module,
so it can be found regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def validate_structure(data):
    """Check that the loaded JSON has the expected top-level structure.

    Args:
        data: object produced by ``json.load``.

    Raises:
        ValueError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data is missing list field '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or "name" not in station:
            raise ValueError(f"Station record #{index} must contain a 'name'")
        if "lines" not in station:
            station["lines"] = []
        if not isinstance(station["lines"], list):
            raise ValueError(f"Station '{station['name']}' has invalid 'lines'")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise ValueError(f"Connection record #{index} must be an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise ValueError(f"Connection record #{index} is missing '{key}'")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway network dataset.

    Args:
        path: path to the JSON file (defaults to ``DATA_FILE_PATH``).

    Returns:
        dict: the JSON content of the file.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or has an invalid structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file: {exc}") from exc
    validate_structure(data)
    return data
