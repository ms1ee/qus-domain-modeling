"""System initialisation, fund management and rider recruitment.

``SystemManager`` wraps the global state held in ``globalvar``. Recruitment
costs 300 funds and triggers when funds are at least 300 and the number of
pending orders exceeds the number of idle riders.
"""

import json
import logging

import globalvar
from rider import Rider, STATE_IDLE

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_funds_threshold": 300,
    "rider_speed": 10,
}
CONFIG = dict(DEFAULT_CONFIG)


def load_config(path):
    """Load system parameters from a JSON file.

    Unknown keys are ignored. Missing keys keep their defaults.

    Args:
        path (str): Path to the JSON configuration file.

    Returns:
        dict: The active configuration after loading.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is not an integer.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    for key in DEFAULT_CONFIG:
        if key in data:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"config value for {key!r} must be an integer")
            CONFIG[key] = value
    return dict(CONFIG)


def init_system():
    """Reset global state and set the initial system parameters.

    Sets funds, an empty rider list, the rider ID counter to 0, the running
    flag to True, the simulated tick to 0 and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("funds", CONFIG["initial_funds"])
    LOGGER.info("system initialised with funds=%s", CONFIG["initial_funds"])


class SystemManager:
    """Core manager for funds, riders, simulation ticks and persistence."""

    @staticmethod
    def get_funds():
        """Return the current fund balance."""
        return globalvar.get_value("funds", 0)

    @staticmethod
    def adjust_funds(delta):
        """Add ``delta`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", SystemManager.get_funds() + delta)

    @staticmethod
    def get_riders():
        """Return the list of riders."""
        return globalvar.get_value("riders") or []

    @staticmethod
    def idle_rider_count():
        """Return the number of riders in the idle state."""
        return sum(1 for r in SystemManager.get_riders() if r.state == STATE_IDLE)

    @staticmethod
    def should_recruit(pending_count):
        """Decide whether a new rider should be recruited.

        Args:
            pending_count (int): Number of orders waiting for a rider.

        Returns:
            bool: True when funds allow recruitment and pending orders exceed
            the number of idle riders.
        """
        return (SystemManager.get_funds() >= CONFIG["recruit_funds_threshold"]
                and pending_count > SystemManager.idle_rider_count())

    @staticmethod
    def recruit_rider():
        """Create a new idle rider and charge the recruitment cost.

        Returns:
            Rider: The newly created rider.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id, speed=CONFIG["rider_speed"])
        SystemManager.get_riders().append(rider)
        SystemManager.adjust_funds(-CONFIG["recruit_cost"])
        LOGGER.info("recruited rider %s", rider_id)
        return rider

    @staticmethod
    def tick_all():
        """Advance the simulation by one tick.

        Every rider moves once. A failure on one rider is logged and does not
        stop the others (error recovery).

        Returns:
            int: The new tick value.
        """
        for rider in SystemManager.get_riders():
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                LOGGER.exception("error while moving rider %s", rider.rider_id)
        tick = globalvar.get_value("tick", 0) + 1
        globalvar.set_value("tick", tick)
        return tick

    @staticmethod
    def check_consistency():
        """Check internal state for inconsistencies.

        Returns:
            list[str]: Human-readable issue descriptions (empty when healthy).
        """
        issues = []
        riders = SystemManager.get_riders()
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy but has no orders")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"rider {rider.rider_id} is outside the map")
        for order in globalvar.get_value("orders") or []:
            if (order.rider_id is not None and order.status != "completed"
                    and order.rider_id not in ids):
                issues.append(f"order {order.id} references missing rider {order.rider_id}")
        return issues

    @staticmethod
    def save_state(path):
        """Persist system parameters, riders and orders as JSON.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "funds": SystemManager.get_funds(),
            "tick": globalvar.get_value("tick", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "config": dict(CONFIG),
            "riders": [r.to_dict() for r in SystemManager.get_riders()],
            "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        LOGGER.info("state saved to %s", path)
