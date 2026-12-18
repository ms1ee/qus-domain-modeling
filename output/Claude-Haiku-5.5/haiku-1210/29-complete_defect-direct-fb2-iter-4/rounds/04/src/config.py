"""Shared constants, tunable parameters and coordinate helpers.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Input coordinates are integers in the range 0-800.
"""

import json
import logging

LOGGER = logging.getLogger("dispatch.config")

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 cells per axis
MIN_COORD = 0
MAX_COORD = MAP_SIZE

# Tunable system parameters. Can be overridden by a JSON configuration file.
PARAMS = {
    "start_funds": 300,
    "recruit_threshold": 300,
    "rider_hire_cost": 300,
    "order_fee": 100,
    "fuel_divisor": 10,
    "rider_speed": 10,
    "load_penalty": 300,
    "hub_x": 100,
    "hub_y": 100,
    "max_run_ticks": 10000,
}


def get_param(name):
    """Return the value of a tunable system parameter.

    Args:
        name: Parameter key present in ``PARAMS``.

    Returns:
        The parameter value.

    Raises:
        KeyError: If the parameter does not exist.
    """
    return PARAMS[name]


def load_config(path="config.json"):
    """Load parameter overrides from a JSON file.

    Only keys that already exist in ``PARAMS`` and map to integers are
    accepted; other keys are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read successfully, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return False
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Failed to read configuration %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        LOGGER.error("Configuration %s must contain a JSON object", path)
        return False
    for key, value in data.items():
        if key in PARAMS and isinstance(value, int) and not isinstance(value, bool):
            PARAMS[key] = value
        else:
            LOGGER.warning("Ignored configuration key %r", key)
    return True


def validate_coordinate(value, label="coordinate"):
    """Validate a single integer coordinate in the range 0-800.

    Args:
        value: The value to validate.
        label: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{label} {value} is out of range {MIN_COORD}-{MAX_COORD}"
        )
    return value


def validate_point(point, label="point"):
    """Validate an ``[x, y]`` point.

    Args:
        point: A list or tuple of two integers.
        label: Human readable name used in error messages.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the structure or any coordinate is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} must be a pair [x, y]")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


def cell_index(value):
    """Return the grid cell index (0-7) containing a coordinate.

    Values equal to the map edge (800) are assigned to the last cell.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        Integer cell index in ``range(GRID_SIZE)``.
    """
    return min(max(value, MIN_COORD) // CELL_SIZE, GRID_SIZE - 1)


def cell_center(value):
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        Integer center coordinate of the containing cell.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x, y):
    """Convert raw map coordinates to grid cell center coordinates.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (cell_center(x), cell_center(y))
