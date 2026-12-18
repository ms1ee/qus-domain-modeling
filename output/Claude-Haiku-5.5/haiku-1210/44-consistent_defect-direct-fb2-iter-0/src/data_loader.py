"""Loads the Beijing Subway network dataset from the bundled JSON file."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content with keys "stations" and "connections".

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON or lacks the expected structure.
    """
    path = os.fspath(path)
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Dataset '{path}' must contain a JSON object at the top level")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"Dataset '{path}' must contain a list under '{key}'")
    return data
