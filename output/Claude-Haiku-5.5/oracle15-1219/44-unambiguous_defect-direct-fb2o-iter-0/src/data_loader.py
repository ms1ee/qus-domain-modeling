"""Loading and saving of the Beijing Subway network data file.

The data file ``subway_data.json`` lives next to this module, so the path is
valid regardless of the current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network data from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content with at least the keys ``stations`` and
        ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks required keys.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data is missing the list '{key}'")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the subway network data to a JSON file.

    Args:
        data: The data dictionary to persist.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
