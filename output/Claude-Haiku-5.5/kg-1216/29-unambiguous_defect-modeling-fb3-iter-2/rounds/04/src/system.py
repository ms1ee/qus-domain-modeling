"""System-level state management: funds, riders, ticks and persistence."""

import json
import logging

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 2000,
    "recruitment_cost": 500,
    "max_riders": 20,
    "delivery_fee": 30,
}


def init_system():
    """Initialise all core parameters and global state.

    Sets funds, empty rider and order lists, the rider ID counter, the
    running flag, the simulated tick and the default configuration.
    """
    globalvar._init()
    for key, value in DEFAULT_CONFIG.items():
        globalvar.set_value(key, value)
    globalvar.set_value("funds", DEFAULT_CONFIG["initial_funds"])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", DEFAULT_CONFIG["initial_funds"])


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Only the keys present in ``DEFAULT_CONFIG`` are accepted.

    Args:
        path: Path to a JSON file mapping parameter names to integers.

    Returns:
        Dict of the effective configuration values.

    Raises:
        ValueError: If the file content is invalid.
        OSError: If the file cannot be read.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration must be a JSON object")
    for key in DEFAULT_CONFIG:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"config '{key}' must be a non-negative integer")
        globalvar.set_value(key, value)
    if "initial_funds" in data:
        globalvar.set_value("funds", data["initial_funds"])
    return {key: globalvar.get_value(key) for key in DEFAULT_CONFIG}


def get_funds():
    """Return the current system fund balance."""
    return globalvar.get_value("funds", 0)


def add_funds(amount):
    """Add ``amount`` (may be negative) to the system funds."""
    globalvar.set_value("funds", get_funds() + int(amount))


def idle_rider_count():
    """Return the number of riders with no assigned orders."""
    return sum(1 for rider in globalvar.get_value("riders", []) if not rider.orders)


def recruit_rider():
    """Create a new rider if funds and capacity allow.

    Returns:
        The new ``Rider``, or None if funds are insufficient or the rider
        limit has been reached.
    """
    cost = globalvar.get_value("recruitment_cost", 0)
    riders = globalvar.get_value("riders", [])
    if get_funds() < cost:
        logger.warning("Cannot recruit rider: insufficient funds")
        return None
    if len(riders) >= globalvar.get_value("max_riders", 0):
        logger.warning("Cannot recruit rider: rider limit reached")
        return None
    rider_id = globalvar.get_value("rider_id_counter", 0) + 1
    globalvar.set_value("rider_id_counter", rider_id)
    add_funds(-cost)
    new_rider = Rider(rider_id)
    riders.append(new_rider)
    logger.info("Recruited rider %s", rider_id)
    return new_rider


def maybe_recruit_rider():
    """Recruit a rider when no rider is currently idle.

    Returns:
        The new ``Rider`` if one was recruited, otherwise None.
    """
    if idle_rider_count() > 0:
        return None
    return recruit_rider()


def advance_tick():
    """Advance simulated time by one tick and move every rider.

    Returns:
        The new current tick value.
    """
    tick = globalvar.get_value("current_tick", 0) + 1
    globalvar.set_value("current_tick", tick)
    for rider in list(globalvar.get_value("riders", [])):
        try:
            rider.move()
        except Exception:  # pragma: no cover - error recovery
            logger.exception("Rider %s failed to move; state reset", rider.rider_id)
            rider.state = 0
    return tick


def save_snapshot(path):
    """Write system parameters, riders and orders to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        The dict that was written.
    """
    data = {
        "funds": get_funds(),
        "current_tick": globalvar.get_value("current_tick", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "recruitment_cost": globalvar.get_value("recruitment_cost"),
        "max_riders": globalvar.get_value("max_riders"),
        "riders": [rider.to_dict() for rider in globalvar.get_value("riders", [])],
        "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("Snapshot saved to %s", path)
    return data
