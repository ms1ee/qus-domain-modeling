"""Loading of the Beijing Subway network data file.

The data file ``subway_data.json`` lives next to this module, so the
loader works regardless of the current working directory.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

try:  # when imported as part of the ``src`` package
    from .models import SubwayNetwork
except ImportError:  # when the src/ directory itself is on sys.path
    from models import SubwayNetwork

DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway JSON file.

    Args:
        path: Path of the JSON file.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is invalid or lacks the required structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("subway data must contain a 'connections' list")
    return data


def load_network(path: str = DATA_FILE_PATH) -> SubwayNetwork:
    """Load the JSON data file and build the subway network model.

    Args:
        path: Path of the JSON file.

    Returns:
        A fully built :class:`models.SubwayNetwork`.
    """
    return SubwayNetwork.from_data(load_subway_data(path))
