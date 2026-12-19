"""Configuration defaults and JSON persistence helpers."""

import copy
import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 300,        # funds at start-up
    "recruit_threshold": 300,    # funds needed to recruit a rider
    "recruit_cost": 300,         # funds consumed by one recruitment
    "delivery_fee": 100,         # income per completed delivery
    "rider_speed": 50,           # units per tick (50 = one grid lattice step)
    "map_size": 800,             # map is map_size x map_size units
    "cell_size": 100,            # each grid cell is cell_size x cell_size units
    "max_ticks_per_order": 2000, # safety limit when running an order to completion
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid values are replaced by defaults.

    Args:
        path: Path to a JSON file. ``None`` returns the defaults.

    Returns:
        A dictionary of system parameters.
    """
    cfg: Dict[str, int] = copy.deepcopy(DEFAULT_CONFIG)
    if not path:
        return cfg
    if not os.path.exists(path):
        logger.warning("config file %s not found, using defaults", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("failed to read config %s: %s", path, exc)
        return cfg
    if not isinstance(data, dict):
        logger.error("config %s must contain a JSON object", path)
        return cfg
    section = data.get("system", data)
    if not isinstance(section, dict):
        return cfg
    for key in DEFAULT_CONFIG:
        value = section.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            cfg[key] = value
        elif value is not None:
            logger.warning("ignoring invalid value for %s: %r", key, value)
    return cfg


def save_json(path: str, data: Dict[str, Any]) -> None:
    """Write ``data`` to ``path`` as JSON using an atomic replace.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    os.replace(tmp_path, path)
    logger.info("state saved to %s", path)
