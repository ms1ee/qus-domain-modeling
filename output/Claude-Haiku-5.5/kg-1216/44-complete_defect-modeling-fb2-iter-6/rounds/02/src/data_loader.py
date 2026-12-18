"""Data access layer for the Beijing Subway dataset.

The dataset lives in ``src/subway_data.json`` and has the structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

``DATA_FILE_PATH`` is resolved relative to this module, so the dataset can be
loaded from any working directory.
"""

import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content of the file as a dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks the required structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Subway data file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data file must contain a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data file is missing the '{key}' list")
    return data


def save_subway_data(data: dict, path=DATA_FILE_PATH) -> None:
    """Write the subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
        path: Destination file path. Defaults to ``DATA_FILE_PATH``.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
