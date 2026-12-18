"""Loading of the Beijing Subway network dataset from the JSON data file.

The dataset file is located next to this module so that the program works
regardless of the current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON data file.

    Returns:
        dict: The JSON content of the file, with at least a "stations" list
        and (optionally) a "connections" list.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not have the expected structure.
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
        raise DataLoadError("Subway data must be a JSON object at the top level")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections", []), list):
        raise DataLoadError("'connections' in subway data must be a list")
    return data
