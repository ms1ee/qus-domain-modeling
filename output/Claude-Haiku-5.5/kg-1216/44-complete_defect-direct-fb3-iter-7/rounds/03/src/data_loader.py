"""Data loading and saving utilities for the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module. ``DATA_FILE_PATH``
is resolved from this file's location, so it works from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, containing ``stations`` and ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or lacks the
            required ``stations``/``connections`` lists.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Invalid JSON in subway data file {path}: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Subway data must contain a list named '{key}'")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
        path: Destination file path. Defaults to ``DATA_FILE_PATH``.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file {path}: {exc}") from exc
