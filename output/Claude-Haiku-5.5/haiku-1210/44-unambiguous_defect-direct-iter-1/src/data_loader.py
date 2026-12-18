"""Data loading utilities for the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` located next to this module,
so it can be loaded correctly from any working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The parsed JSON content with at least the keys
              ``stations`` and ``connections``.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or lacks required keys.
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
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise DataLoadError(f"Subway data is missing required keys: {', '.join(missing)}")
    return data
