"""Data loading utilities for the Beijing Subway network.

The subway network is stored in ``subway_data.json`` located next to this
module. ``DATA_FILE_PATH`` is resolved from the location of this file so the
program works regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataError(Exception):
    """Raised when the subway data file cannot be read or is malformed."""


def load_subway_data(path):
    """Load the subway network JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The parsed JSON content with ``stations`` and ``connections`` lists.

    Raises:
        DataError: If the file is missing, not valid JSON, or structurally wrong.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataError(f"data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"cannot read data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataError("top-level JSON value must be an object")
    if not isinstance(data.get("stations"), list):
        raise DataError("'stations' must be a list")
    if not isinstance(data.get("connections"), list):
        raise DataError("'connections' must be a list")
    return data
