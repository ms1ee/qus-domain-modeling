"""Global configuration constants and settings loader for the dispatch simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Streets lie on grid lines (coordinates that are multiples of 100), and
restaurant/customer locations are the cell centers (coordinates of the form
100k + 50). Path planning operates on a 50-unit lattice so that cell centers
and street intersections are both representable.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE            # 8 x 8 grid
LATTICE_STEP = 50                             # planner resolution
LATTICE_MAX_INDEX = MAP_SIZE // LATTICE_STEP  # 16

MIN_RIDER_SPEED = 50      # units per tick
MAX_RIDER_SPEED = 100     # units per tick

LOAD_PENALTY = 200        # assignment score penalty per active order
OFF_ROAD_PENALTY = 1.5    # cost multiplier for leaving the street network

CONFIG_FILE = "config.json"

DEFAULT_SETTINGS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_cost": 200,
    "max_riders": 20,
    "delivery_fee": 50,
    "operating_cost_per_tick": 1,
}


def load_settings(path: str = CONFIG_FILE) -> Dict[str, Any]:
    """Load system parameters, falling back to defaults.

    Args:
        path: Path of the JSON configuration file. A missing file is not an
            error; defaults are used instead.

    Returns:
        A dictionary containing every key in ``DEFAULT_SETTINGS``.
    """
    settings: Dict[str, Any] = dict(DEFAULT_SETTINGS)
    if not os.path.exists(path):
        return settings

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration '%s': %s", path, exc)
        return settings

    if not isinstance(data, dict):
        logger.warning("Configuration '%s' must contain a JSON object", path)
        return settings

    for key in DEFAULT_SETTINGS:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            settings[key] = value
        else:
            logger.warning("Ignoring invalid value for '%s' in '%s'", key, path)
    return settings
