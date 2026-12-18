"""Loading of the Beijing Subway network dataset (subway_data.json)."""
import json
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset file and return its JSON content as a dict.

    Args:
        path: Path of the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict with the keys "stations" and "connections".

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON or has the wrong shape.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError("subway data must contain a list under '%s'" % key)
    return data
