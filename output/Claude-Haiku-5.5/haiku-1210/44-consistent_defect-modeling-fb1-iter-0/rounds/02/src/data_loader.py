"""
Data loading utilities for the Beijing Subway fare calculation system.

The raw network dataset is stored in ``subway_data.json`` located next to
this module, so it can be found regardless of the current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load the raw subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, guaranteed to contain the keys
              ``"stations"`` and ``"connections"`` (defaulting to empty lists).

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or not an object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data file must contain a JSON object")

    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data
