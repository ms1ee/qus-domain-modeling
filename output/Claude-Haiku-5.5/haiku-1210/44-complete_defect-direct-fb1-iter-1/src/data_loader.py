"""Loading of the Beijing Subway raw dataset (subway_data.json)."""
import json
import os

# Absolute path of the bundled dataset, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, containing the keys "stations" and "connections".

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks the required keys.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Subway data in '{path}' must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data in '{path}' is missing the list '{key}'")
    return data
