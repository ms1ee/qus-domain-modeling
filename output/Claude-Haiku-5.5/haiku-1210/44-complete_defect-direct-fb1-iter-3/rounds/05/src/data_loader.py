"""Loading of the Beijing Subway raw dataset (subway_data.json).

The data file lives next to this module, so the path is valid no matter
which directory the program is started from.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load a JSON file and return its content.

    The content is returned as parsed; for the subway dataset it is a dict
    with the keys "stations" and "connections".

    Args:
        path: Path of the JSON file to read. Defaults to DATA_FILE_PATH.

    Returns:
        The JSON content of the file (normally a dict).

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"File is not valid JSON: {exc}") from exc
