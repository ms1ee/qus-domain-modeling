"""Loading of the Beijing Subway network dataset from the JSON data file.

The data file is expected to follow this structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Read the subway dataset JSON file and return its decoded content.

    Args:
        path: Path to the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        The decoded JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or not a JSON object.
    """
    file_path = os.fspath(path)
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"data file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("data file must contain a JSON object at the top level")
    return data
