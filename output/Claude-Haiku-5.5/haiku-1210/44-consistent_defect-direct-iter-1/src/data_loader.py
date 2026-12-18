"""Loading of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module and is loaded
through :func:`load_subway_data`.
"""

import json
import os

from errors import DataError

#: Absolute path of ``subway_data.json``; valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, with ``stations`` and ``connections`` lists.

    Raises:
        DataError: If the file cannot be read, is not valid JSON, or does not
            have the expected structure.
    """
    path = os.fspath(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataError("subway data must contain a 'connections' list")
    return data
