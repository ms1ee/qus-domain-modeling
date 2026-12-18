"""Global configuration constants and tunable parameters for the dispatch simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Points whose coordinates are both multiples of 100 are locations
(restaurants / customers / intersections). Every other point on a grid line
(x or y a multiple of 100) is a street. Points on neither are off-road.
"""

import json

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 cells per side
COORD_MIN = 0
COORD_MAX = MAP_SIZE

# Map rendering resolution: one ASCII character per 50 units.
DISPLAY_RESOLUTION = 50

# Tunable simulation parameters. May be overridden by a JSON configuration file.
PARAMS = {
    "initial_funds": 2000,
    "recruit_cost": 300,
    "max_riders": 10,
    "base_speed": CELL_SIZE,
    "speed_step": 0,
    "load_penalty": 200,
    "max_wait_ticks": 2,
}


def get_param(key):
    """Return the current value of a tunable parameter.

    Args:
        key: Name of the parameter (a key of PARAMS).

    Returns:
        The parameter value.

    Raises:
        KeyError: If the parameter does not exist.
    """
    return PARAMS[key]


def load_params(path):
    """Load tunable parameters from a JSON file and merge them into PARAMS.

    Unknown keys are ignored. Known keys must be non-negative integers.

    Args:
        path: Path to a JSON file containing a single object.

    Returns:
        A copy of the updated parameter dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or contains invalid values.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"malformed configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if key not in PARAMS:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"invalid value for parameter '{key}': {value!r}")
        PARAMS[key] = value
    if PARAMS["base_speed"] <= 0:
        raise ValueError("base_speed must be positive")
    return dict(PARAMS)
