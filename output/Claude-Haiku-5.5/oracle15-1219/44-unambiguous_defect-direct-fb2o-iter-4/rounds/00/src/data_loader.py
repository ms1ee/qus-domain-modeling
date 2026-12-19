"""Loading and saving of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module, so it can be
located correctly regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content as a dict.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict with the keys ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or its top level is not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    return data


def save_subway_data(data, path):
    """Write a dataset dict to a JSON file (used after data updates).

    Args:
        data: Dataset dict with ``stations`` and ``connections`` keys.
        path: Destination file path. Must be given explicitly so that the
            bundled dataset is never overwritten by accident.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
