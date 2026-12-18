"""Loading of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content with at least the keys ``stations`` and
        ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or does not match the expected schema.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)  # json.JSONDecodeError is a ValueError subclass

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data is missing the list '{key}'")
    return data
