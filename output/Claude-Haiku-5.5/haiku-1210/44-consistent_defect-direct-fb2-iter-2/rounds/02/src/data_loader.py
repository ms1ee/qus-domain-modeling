"""Loading of the Beijing Subway raw dataset (subway_data.json)."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The parsed JSON content as a dictionary with keys
        "stations" (list) and "connections" (list).

    Raises:
        DataLoadError: If the file is missing, unreadable, malformed JSON,
            or does not have the expected top-level structure.
    """
    if not os.path.isfile(path):
        raise DataLoadError(f"data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise DataLoadError(f"unable to read data file '{path}': {exc}") from exc

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("stations"), list)
        or not isinstance(data.get("connections"), list)
    ):
        raise DataLoadError(
            "data file must be a JSON object with 'stations' and 'connections' lists"
        )
    return data
