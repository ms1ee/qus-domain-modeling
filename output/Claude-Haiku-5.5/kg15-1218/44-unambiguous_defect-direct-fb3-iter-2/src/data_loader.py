"""Loading of the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` located next to this module,
so it can be found regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, always containing the ``stations`` and
        ``connections`` keys (empty lists if missing).

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or has the wrong layout.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    data.setdefault("stations", [])
    data.setdefault("connections", [])

    if not isinstance(data["stations"], list) or not isinstance(data["connections"], list):
        raise ValueError("'stations' and 'connections' must be JSON arrays")

    return data
