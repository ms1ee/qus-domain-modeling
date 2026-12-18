"""System-wide constants and tunable parameters.

Map constants describe the 800x800 coordinate system split into an 8x8 grid
of 100x100 cells. Tunable parameters may be overridden from a JSON file with
:func:`load_params`.
"""

import json
import logging

logger = logging.getLogger("dispatch")

# Map geometry (fixed)
GRID_CELLS = 8
CELL_SIZE = 100
MAP_SIZE = GRID_CELLS * CELL_SIZE  # 800
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Tunable parameters
INITIAL_FUNDS = 10000
RIDER_RECRUIT_COST = 500
OPERATING_COST_PER_RIDER_TICK = 1
DELIVERY_FEE = 30
MAX_RIDERS = 20
RIDER_SPEED = 10          # map units per tick
WAIT_LIMIT = 3            # ticks a rider yields before forcing progress
TURN_PENALTY = 0.5        # extra path cost for a right-angle turn
OCCUPIED_PENALTY = 3.0    # extra path cost for an occupied intersection

TUNABLE_NAMES = (
    "INITIAL_FUNDS",
    "RIDER_RECRUIT_COST",
    "OPERATING_COST_PER_RIDER_TICK",
    "DELIVERY_FEE",
    "MAX_RIDERS",
    "RIDER_SPEED",
    "WAIT_LIMIT",
    "TURN_PENALTY",
    "OCCUPIED_PENALTY",
)


def load_params(path):
    """Override tunable parameters from a JSON configuration file.

    The file must contain a JSON object. Parameters may appear at the top
    level or inside a ``"parameters"`` object. Unknown keys are ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The parameters that were applied, mapping name to value.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is malformed or a value is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object.")
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        raise ValueError("'parameters' must be a JSON object.")

    module_globals = globals()
    applied = {}
    for name in TUNABLE_NAMES:
        if name not in params:
            continue
        current = module_globals[name]
        try:
            value = type(current)(params[name])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid value for {name}: {exc}") from exc
        module_globals[name] = value
        applied[name] = value

    if RIDER_SPEED <= 0:
        raise ValueError("RIDER_SPEED must be positive.")
    if MAX_RIDERS < 1:
        raise ValueError("MAX_RIDERS must be at least 1.")
    logger.info("Loaded configuration from %s: %s", path, applied)
    return applied
