"""Loading of the Beijing Subway network dataset from ``subway_data.json``."""

import json
import os

# Absolute path of the dataset file, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Top-level keys every dataset file must provide.
REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, with at least the keys 'stations' and 'connections'.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks required structure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Dataset {path} must contain a JSON object at the top level")

    for key in REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Dataset {path} must contain a list under key '{key}'")

    return data
