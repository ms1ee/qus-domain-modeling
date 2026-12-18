"""Loading of the raw Beijing Subway dataset stored in subway_data.json."""

import json
import os

from errors import DataError

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON data file.

    Returns:
        The parsed JSON content as a dictionary with 'stations' and 'connections' lists.

    Raises:
        DataError: If the file is missing, unreadable, not valid JSON or structurally wrong.
    """
    path = os.fspath(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataError(f"Subway data must contain a list under '{key}'")
    return data
