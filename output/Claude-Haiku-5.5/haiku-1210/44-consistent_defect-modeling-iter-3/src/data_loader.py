"""
Data loading utilities for the Beijing Subway fare calculation system.

The network dataset is stored in ``subway_data.json`` located next to this
module. ``DATA_FILE_PATH`` resolves to that file regardless of the current
working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content with the keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or lacks the
            required top-level keys.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read data file: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")
    if "stations" not in data or not isinstance(data["stations"], list):
        raise DataLoadError("Data file must contain a 'stations' list")
    if "connections" not in data or not isinstance(data["connections"], list):
        raise DataLoadError("Data file must contain a 'connections' list")
    return data
