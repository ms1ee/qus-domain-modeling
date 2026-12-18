"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The data file is located relative to this module so that the program can be
started from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, containing the keys ``stations`` and
        ``connections``.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or does not
            contain the expected top-level structure.
    """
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
        raise DataLoadError("Data file must contain a JSON object at the top level")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("Data file must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("Data file must contain a 'connections' list")
    return data
