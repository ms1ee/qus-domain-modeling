"""Loading and saving of the Beijing Subway dataset (subway_data.json).

The data file is located relative to this module, so the loader works
regardless of the current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file.

    Returns:
        dict: The JSON content, with at least the keys "stations" and "connections".

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks required keys.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"subway data is missing the '{key}' section")
    return data


def save_subway_data(data, path):
    """Write the subway dataset to a JSON file.

    Args:
        data: Dataset dictionary in the same layout as the source file.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
