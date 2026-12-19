"""Loading of the Beijing Subway network dataset from subway_data.json."""

import json
import os

# Absolute path of the bundled dataset, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Top-level keys that every dataset file must contain.
REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content with at least the keys 'stations' and 'connections'.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or structurally invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Dataset '{path}' must contain a JSON object at top level")

    for key in REQUIRED_KEYS:
        if key not in data:
            raise ValueError(f"Dataset '{path}' is missing required key '{key}'")
        if not isinstance(data[key], list):
            raise ValueError(f"Dataset key '{key}' must be a list")

    return data
