"""Loading of the Beijing Subway dataset stored in subway_data.json."""

import json
import os

from errors import DataLoadError

# Absolute path of src/subway_data.json, independent of the working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(_SRC_DIR, "subway_data.json")


def load_subway_data(path=None):
    """Load and minimally validate the subway dataset.

    Args:
        path: Optional path of the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content, containing "stations" and "connections" lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not have the expected structure.
    """
    file_path = DATA_FILE_PATH if path is None else path
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Missing or invalid '{key}' list in subway data")
    return data
