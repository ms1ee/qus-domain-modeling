"""Loading of the Beijing Subway dataset from the bundled JSON file."""

import json
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict with keys "stations" (list of {"name", "lines"}) and
        "connections" (list of {"source", "dest", "distance", "line"}).

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or lacks the required structure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("subway data must contain a 'connections' list")
    return data
