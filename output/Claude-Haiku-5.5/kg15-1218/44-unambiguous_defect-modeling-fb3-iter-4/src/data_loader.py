"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The data file lives next to this module, so :data:`DATA_FILE_PATH` is valid
regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway dataset.

    Args:
        path: Path to the JSON file. Defaults to :data:`DATA_FILE_PATH`.

    Returns:
        dict with keys ``stations`` and ``connections`` (missing keys default
        to empty lists).

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or not an object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("subway data root must be a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data
