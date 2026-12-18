"""Loading of the Beijing Subway dataset from subway_data.json."""

import json
import os

from errors import DataError

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: path to the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict with keys 'stations' and 'connections'.

    Raises:
        DataError: if the file is missing, unreadable, not valid JSON,
            or does not have the expected top-level structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
        raise DataError("subway data must contain 'stations' and 'connections' keys")
    return data
