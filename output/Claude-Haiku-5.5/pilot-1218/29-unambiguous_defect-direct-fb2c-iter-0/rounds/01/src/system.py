"""System-level state: initialisation, funds, recruitment, tick loop and persistence."""

import json
import logging

import globalvar
from rider import Rider

logger = logging.getLogger("dispatch.system")

DEFAULTS = {
    "initial_funds": 5000,
    "rider_cost": 500,
    "max_riders": 20,
    "operating_cost_per_busy_rider": 1,
}
_config = dict(DEFAULTS)


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to a JSON file containing any subset of DEFAULTS keys.

    Returns:
        True if the file was read successfully, False otherwise.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not load config %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.warning("config %s must contain a JSON object", path)
        return False
    for key in DEFAULTS:
        if key in data:
            try:
                _config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("invalid value for config key %s", key)
    return True


def get_config(key):
    """Return a configuration parameter value."""
    return _config[key]


def init_system():
    """Initialise all core parameters and global variables.

    Sets the starting funds, empty rider list, rider ID counter, running state,
    simulated time and order storage.
    """
    globalvar._init()
    globalvar.set_value("funds", _config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("system initialised with funds=%s", _config["initial_funds"])


def get_funds():
    """Return the current system fund balance."""
    return globalvar.get_value("funds", 0)


def adjust_funds(delta):
    """Add ``delta`` (may be negative) to the system funds."""
    globalvar.set_value("funds", get_funds() + delta)


def is_running():
    """Return the main-loop running flag."""
    return bool(globalvar.get_value("running", False))


def stop():
    """Clear the running flag so the main loop exits."""
    globalvar.set_value("running", False)


def recruit_rider():
    """Create a new rider if funds and the rider cap allow it.

    Returns:
        The newly created Rider, or None if recruitment is not possible.
    """
    riders = globalvar.get_value("riders", [])
    if len(riders) >= _config["max_riders"]:
        return None
    cost = _config["rider_cost"]
    if get_funds() < cost:
        return None
    counter = globalvar.get_value("rider_id_counter", 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    adjust_funds(-cost)
    new_rider = Rider(counter)
    riders.append(new_rider)
    logger.info("recruited rider %s", counter)
    return new_rider


def remove_idle_rider(rider_id):
    """Remove an idle rider from the system.

    Args:
        rider_id: Identifier of the rider to remove.

    Returns:
        True if a rider was removed, False if not found or still busy.
    """
    riders = globalvar.get_value("riders", [])
    for rider in riders:
        if rider.rider_id == rider_id and not rider.orders:
            riders.remove(rider)
            logger.info("removed rider %s", rider_id)
            return True
    return False


def tick_once():
    """Advance simulated time by one tick and move every rider.

    Busy riders incur the operating cost configured for the system.

    Returns:
        The new tick number.
    """
    tick = globalvar.get_value("tick", 0) + 1
    globalvar.set_value("tick", tick)
    busy = 0
    for rider in list(globalvar.get_value("riders", [])):
        was_busy = bool(rider.orders)
        rider.move()
        if was_busy:
            busy += 1
    if busy:
        adjust_funds(-busy * _config["operating_cost_per_busy_rider"])
    return tick


def check_consistency():
    """Validate internal state and return a list of problems found.

    Returns:
        List of human-readable issue strings (empty if consistent).
    """
    issues = []
    seen = set()
    for rider in globalvar.get_value("riders", []):
        if rider.rider_id in seen:
            issues.append(f"duplicate rider id {rider.rider_id}")
        seen.add(rider.rider_id)
        if not rider.orders and rider.state != 0:
            issues.append(f"rider {rider.rider_id} has no orders but state={rider.state}")
        for order in rider.orders:
            if order.status == "completed":
                issues.append(f"rider {rider.rider_id} still holds completed order {order.id}")
    return issues


def save_state(path):
    """Persist parameters, funds, riders and orders to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "tick": globalvar.get_value("tick", 0),
        "funds": get_funds(),
        "config": dict(_config),
        "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    logger.info("state saved to %s", path)


class SystemManager:
    """Object-oriented facade over the module-level system state."""

    @property
    def funds(self):
        """Current fund balance."""
        return get_funds()

    @property
    def riders(self):
        """List of riders currently in the system."""
        return globalvar.get_value("riders", [])

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return is_running()

    def stop(self):
        """Request shutdown of the main loop."""
        stop()

    def recruit(self):
        """Attempt to recruit a rider; returns the Rider or None."""
        return recruit_rider()

    def tick(self):
        """Advance one tick and return the new tick number."""
        return tick_once()
