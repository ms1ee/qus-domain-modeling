"""Loading of the Beijing Subway network dataset from JSON.

The dataset file ``subway_data.json`` lives next to this module and has the
structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str,
                      "distance": int (meters), "line": str}]}
"""
import json
import os

from errors import DataError

# Absolute path of subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The JSON content as a dictionary with ``stations`` and ``connections``
        lists (missing lists are normalised to empty lists).

    Raises:
        DataError: If the file cannot be read, is not valid JSON, or does not
            have the expected structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise DataError(f"cannot read subway data file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"subway data file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise DataError("subway data root must be a JSON object")

    stations = data.setdefault("stations", [])
    connections = data.setdefault("connections", [])
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise DataError("'stations' and 'connections' must be JSON arrays")
    return data
