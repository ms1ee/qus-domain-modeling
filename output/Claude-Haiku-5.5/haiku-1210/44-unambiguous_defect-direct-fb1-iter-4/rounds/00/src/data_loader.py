"""Loading of the Beijing Subway dataset from subway_data.json."""

import json
import os

# Absolute path of the bundled dataset, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=None):
    """Load the subway dataset and return its JSON content.

    Args:
        path: Optional path to a JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict containing the "stations" and "connections" lists.

    Raises:
        DataLoadError: if the file is missing, is not valid JSON, or is malformed.
    """
    file_path = DATA_FILE_PATH if path is None else path
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"subway data must contain a list named '{key}'")
    return data
