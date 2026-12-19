"""Loading of the Beijing Subway network dataset from ``subway_data.json``."""

import json
import os

# Absolute path of the dataset file, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load the subway dataset and return its JSON content as a dictionary.

    The returned dictionary has the shape::

        {"stations": [{"name": str, "lines": [str]}],
         "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file content is not a JSON object.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"subway data in '{path}' must be a JSON object")
    return data
```
