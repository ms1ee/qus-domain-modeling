"""Data loading utilities for the Beijing Subway dataset.

The raw network data is stored in ``subway_data.json`` located next to this
module. ``DATA_FILE_PATH`` resolves that file from the module location so the
program works from any current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, containing the lists "stations" and "connections".

    Raises:
        DataLoadError: If the file cannot be read, is not valid JSON, or does
            not contain the expected structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(
            f"Subway data file '{path}' is not valid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data is missing the list '{key}'")
    return data
