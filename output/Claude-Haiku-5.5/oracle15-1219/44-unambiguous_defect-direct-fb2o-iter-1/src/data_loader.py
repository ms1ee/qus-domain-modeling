"""Loading of the Beijing Subway raw dataset from the JSON data file."""

import json
import os

from models import SubwayDataError

# Absolute path of subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: path to the JSON data file.

    Returns:
        dict: the JSON content with at least the keys "stations" and "connections".

    Raises:
        SubwayDataError: if the file is missing, unreadable, not valid JSON, or
            does not have the expected structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise SubwayDataError(f"data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SubwayDataError(f"data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise SubwayDataError(f"cannot read data file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise SubwayDataError("data file root must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise SubwayDataError(f"data file must contain a list under key '{key}'")
    return data
