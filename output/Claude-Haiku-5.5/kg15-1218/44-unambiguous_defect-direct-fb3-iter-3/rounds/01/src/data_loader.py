"""Loading and saving of the Beijing Subway dataset (subway_data.json).

The dataset has the form:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset stored at ``path``.

    Args:
        path: Path of the JSON file.

    Returns:
        dict: The JSON content, guaranteed to contain list-valued
        "stations" and "connections" keys.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON or has the wrong structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object at the top level")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"subway data is missing the '{key}' key")
        if not isinstance(data[key], list):
            raise ValueError(f"subway data key '{key}' must be a list")
    return data


def save_subway_data(path, data):
    """Write the dataset ``data`` to ``path`` as formatted JSON.

    Args:
        path: Destination file path.
        data: Dataset dict with "stations" and "connections" keys.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
