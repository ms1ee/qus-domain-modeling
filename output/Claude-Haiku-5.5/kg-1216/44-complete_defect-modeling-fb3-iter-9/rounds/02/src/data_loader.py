"""Loading and saving of the Beijing Subway JSON dataset.

The dataset file ``subway_data.json`` lives next to this module, so
``DATA_FILE_PATH`` is valid regardless of the current working directory.
"""

import json
import os

from errors import DataError

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset from ``path`` and return its JSON content as a dict.

    Raises:
        DataError: if the file is missing, not valid JSON, or lacks the
            required top-level ``stations`` and ``connections`` keys.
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


def save_subway_data(data, path):
    """Write the dataset dictionary ``data`` to ``path`` as formatted JSON."""
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    except OSError as exc:
        raise DataError(f"cannot write subway data file: {exc}") from exc
