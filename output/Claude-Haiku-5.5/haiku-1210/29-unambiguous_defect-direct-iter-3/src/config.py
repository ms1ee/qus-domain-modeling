"""System-wide constants and optional JSON configuration support.

All tunable parameters live here. Modules reference them through the
``config`` module object (not ``from config import ...``) so that values
loaded at runtime via :func:`load_config` take effect everywhere.
"""

import json
import logging

logger = logging.getLogger(__name__)

# Map geometry: 800x800 units, 100x100 unit cells, 8x8 grid.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8

# Economics and capacity (configurable through JSON).
INITIAL_FUNDS = 1000
RECRUIT_COST = 200
OPERATING_COST_PER_RIDER_TICK = 1
DELIVERY_FEE = 30
MAX_RIDERS = 20
SPEED_OPTIONS = (100, 200)  # units per tick; always whole grid steps
LOAD_PENALTY = 200  # distance penalty per already-assigned order
STALL_LIMIT = 3  # ticks a rider waits before it may ignore congestion

DEFAULT_STATE_FILE = "data/state.json"

# Rider state enumeration.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking up",
    STATE_DELIVERING: "Delivering",
}

# Parameters that may be overridden from a JSON configuration file.
CONFIGURABLE_KEYS = (
    "INITIAL_FUNDS",
    "RECRUIT_COST",
    "OPERATING_COST_PER_RIDER_TICK",
    "DELIVERY_FEE",
    "MAX_RIDERS",
    "SPEED_OPTIONS",
    "LOAD_PENALTY",
    "STALL_LIMIT",
)


def load_config(path):
    """Load system parameters from a JSON file and apply them.

    The file may either be a flat object of parameter names or an object
    with a ``"parameters"`` key holding that object. Unknown keys are
    ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The parameters that were applied.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        raise ValueError("'parameters' must be a JSON object")

    applied = {}
    module_globals = globals()
    for key in CONFIGURABLE_KEYS:
        if key not in params:
            continue
        value = params[key]
        if key == "SPEED_OPTIONS":
            if (not isinstance(value, (list, tuple)) or not value
                    or not all(isinstance(v, int) and not isinstance(v, bool)
                               and v > 0 for v in value)):
                raise ValueError("SPEED_OPTIONS must be a non-empty list "
                                 "of positive integers")
            value = tuple(value)
        else:
            if (not isinstance(value, int) or isinstance(value, bool)
                    or value < 0):
                raise ValueError(f"{key} must be a non-negative integer")
        module_globals[key] = value
        applied[key] = value
    logger.info("Applied configuration parameters: %s", applied)
    return applied
