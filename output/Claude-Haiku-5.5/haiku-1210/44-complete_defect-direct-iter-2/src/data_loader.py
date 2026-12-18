"""Loading of the Beijing Subway dataset from subway_data.json.

The data file is located next to this module, so the loader works from any
working directory.
"""

import json
import os


_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json.
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: path of the JSON file (defaults to DATA_FILE_PATH).

    Returns:
        dict: the JSON content with keys "stations" and "connections".

    Raises:
        DataLoadError: if the file is missing, unreadable, not valid JSON,
            or does not follow the expected structure.
    """
    path = os.fspath(path)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("stations"), list)
        or not isinstance(data.get("connections"), list)
    ):
        raise DataLoadError(
            "Subway data must be an object with 'stations' and 'connections' lists"
        )
    return data
