"""Loading of the Beijing Subway dataset from the bundled JSON file.

The data file is located relative to this module, so the loader works from
any current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The parsed JSON content with keys ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or its top level is not an object.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Dataset file '{path}' must contain a JSON object")
    return data
