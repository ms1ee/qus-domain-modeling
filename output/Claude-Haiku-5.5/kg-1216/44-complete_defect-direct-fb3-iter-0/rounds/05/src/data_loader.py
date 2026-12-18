"""Data loading utilities for the Beijing Subway dataset.

The dataset is stored in ``subway_data.json`` next to this module. The path is
resolved relative to this file, so the program works from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load the subway dataset JSON file and return its content as a dict.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON object with ``stations`` and ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON, or
            does not have the expected structure.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Subway data is missing list field '{key}'")
    return data


def save_subway_data(data, path=DATA_FILE_PATH) -> None:
    """Write the dataset dict back to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
