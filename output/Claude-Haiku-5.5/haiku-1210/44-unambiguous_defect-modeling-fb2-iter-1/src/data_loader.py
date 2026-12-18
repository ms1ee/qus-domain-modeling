"""Loading and saving of the Beijing Subway dataset stored in subway_data.json."""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway dataset from a JSON file and return its content as a dict.

    Args:
        path: Path of the JSON file. Defaults to the bundled src/subway_data.json.

    Returns:
        The parsed JSON content, guaranteed to contain list-valued
        "stations" and "connections" keys.

    Raises:
        DataLoadError: If the file is missing, malformed, or structurally invalid.
    """
    path = os.fspath(path)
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
    if "stations" not in data:
        data["stations"] = []
    if "connections" not in data:
        data["connections"] = []
    if not isinstance(data["stations"], list) or not isinstance(data["connections"], list):
        raise DataLoadError("'stations' and 'connections' must be lists")
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Persist the dataset to a JSON file atomically.

    Args:
        data: Dataset dictionary in the same layout as subway_data.json.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    path = os.fspath(path)
    tmp_path = f"{path}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except OSError as exc:
        raise DataLoadError(f"Cannot write data file: {path} ({exc})") from exc
