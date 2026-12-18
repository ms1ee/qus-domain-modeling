"""Data loading utilities for the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module. The path is
resolved relative to this file so the program works from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def _validate_structure(data):
    """Check that the loaded JSON has the top-level layout the system expects.

    Args:
        data: The object produced by ``json.load``.

    Raises:
        DataLoadError: If the structure is not a dict with list-valued
            ``stations`` and ``connections`` keys.
    """
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise DataLoadError(f"subway data is missing the '{key}' key")
        if not isinstance(data[key], list):
            raise DataLoadError(f"subway data key '{key}' must be a list")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The parsed JSON content with ``stations`` and ``connections`` keys.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or has an invalid structure.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file {path}: {exc}") from exc
    _validate_structure(data)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset back to a JSON file.

    Args:
        data: Dataset dict with ``stations`` and ``connections`` keys.
        path: Destination file path. Defaults to ``DATA_FILE_PATH``.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"cannot write subway data file {path}: {exc}") from exc
