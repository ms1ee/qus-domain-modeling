"""Loading of the raw Beijing Subway network dataset from JSON."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Read the subway dataset file and return its JSON content as a dictionary.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The parsed JSON object as a dict.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON or not a JSON object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Subway data file must contain a JSON object: {path}")
    return data
