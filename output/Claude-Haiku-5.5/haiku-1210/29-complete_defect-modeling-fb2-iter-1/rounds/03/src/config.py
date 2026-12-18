"""System-wide configuration constants and runtime-tunable parameters.

Fixed geometry values describe the 800x800 map split into an 8x8 grid of
100x100 cells. The ``CONFIG`` dictionary holds parameters that may be
overridden from a JSON configuration file at start-up.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE
CELL_CENTER_OFFSET = CELL_SIZE // 2

STATE_FILE = "dispatch_state.json"
CONFIG_FILE = "dispatch_config.json"

# Runtime-tunable parameters (integers only).
# Riders spawn at the cell centre of the middle cell (400 snaps to 450).
CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 120,
    "rider_speed": 10,
    "max_riders": 50,
    "max_ticks_per_order": 10000,
    "spawn_x": 450,
    "spawn_y": 450,
}


def load_config_file(path=CONFIG_FILE):
    """Load overrides for ``CONFIG`` from a JSON file if it exists.

    Unknown keys and invalid values are reported through logging and
    ignored, so a malformed file never prevents start-up.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read and applied, False otherwise.
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration file %s: %s", path, exc)
        return False

    if not isinstance(data, dict):
        logger.error("Configuration file %s must contain a JSON object", path)
        return False

    for key, value in data.items():
        if key not in CONFIG:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Configuration key '%s' must be an integer", key)
            continue
        if key in ("rider_speed", "max_riders", "max_ticks_per_order") and value <= 0:
            logger.warning("Configuration key '%s' must be positive", key)
            continue
        CONFIG[key] = value
    logger.info("Configuration loaded from %s", path)
    return True
