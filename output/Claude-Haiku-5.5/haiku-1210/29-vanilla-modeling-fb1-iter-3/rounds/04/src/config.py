"""Central configuration constants for the food delivery dispatch simulator.

Every module reads its tunable parameters from this module at the time they
are needed, so values overridden through :func:`load_config_file` take effect
for subsequently created objects.
"""

import json
import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
INITIAL_FUNDS = 1000
RIDER_COST = 300
RIDER_SPAWN_X = 435
RIDER_SPAWN_Y = 385
RIDER_SPEED = 10
MAX_ORDERS_PER_RIDER = 3
MAX_SIMULATION_TICKS = 10000
MAX_TICKS_PER_COMMAND = 100000
LOG_LEVEL = "WARNING"
DEFAULT_STATE_FILE = "dispatch_state.json"


def snapshot():
    """Return all uppercase configuration constants as a dictionary.

    Returns:
        dict: Mapping of parameter name to its current value.
    """
    return {name: value for name, value in globals().items() if name.isupper()}


def load_config_file(path):
    """Load parameter overrides from a JSON file.

    Unknown parameters are ignored with a warning. Values whose type does not
    match the existing parameter type are rejected.

    Args:
        path (str): Path to a JSON object of parameter overrides.

    Returns:
        dict: The overrides that were applied.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is malformed or has wrong types.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")

    current = snapshot()
    applied = {}
    for key, value in data.items():
        name = str(key).upper()
        if name not in current:
            logger.warning("Ignoring unknown configuration parameter '%s'", key)
            continue
        if not isinstance(value, type(current[name])):
            raise ValueError(
                f"parameter '{name}' expects {type(current[name]).__name__}"
            )
        globals()[name] = value
        applied[name] = value
        logger.info("Configuration override %s=%r", name, value)
    return applied
