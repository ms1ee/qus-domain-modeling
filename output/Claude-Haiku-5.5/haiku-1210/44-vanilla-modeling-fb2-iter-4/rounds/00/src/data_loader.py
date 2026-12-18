"""Loading of the Beijing Subway network dataset from subway_data.json."""

import json
import os

from errors import DataError

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
)


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: Path to the subway data JSON file.

    Returns:
        dict with keys "stations" and "connections".

    Raises:
        DataError: If the file is missing, unreadable, or structurally invalid.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise DataError(f"Subway data file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise DataError(f"Subway data file is not valid JSON: {exc}") from None
    except OSError as exc:
        raise DataError(f"Cannot read subway data file '{path}': {exc}") from None

    if not isinstance(data, dict):
        raise DataError("Subway data root must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataError(f"Subway data is missing the list '{key}'")
    return data
