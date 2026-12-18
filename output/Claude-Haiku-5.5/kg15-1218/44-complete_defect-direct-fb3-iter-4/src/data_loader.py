"""Loading of the Beijing Subway dataset from the bundled JSON file."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to the bundled subway_data.json.

    Returns:
        dict: The parsed JSON content with "stations" and "connections" keys.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON or lacks the expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"subway data file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"subway data is missing the '{key}' key")
    return data
