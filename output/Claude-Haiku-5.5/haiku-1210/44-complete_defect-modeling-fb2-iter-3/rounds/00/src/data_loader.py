"""Data loading utilities for the Beijing Subway dataset.

The dataset is stored in ``subway_data.json`` located next to this module,
so the loader works regardless of the current working directory.
"""
import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)

REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=None) -> dict:
    """Load the subway dataset from a JSON file.

    Args:
        path: Optional path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or lacks
            the required top-level keys.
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
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data:
            raise DataLoadError(f"subway data is missing the '{key}' section")
    return data
