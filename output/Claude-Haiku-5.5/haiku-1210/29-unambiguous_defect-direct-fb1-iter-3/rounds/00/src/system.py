"""System resource and state management (funds, riders, simulation clock)."""

import json
import logging

import globalvar
from globalvar import get_value, set_value
from order_model import Order
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "max_riders": 20,
    "max_orders_per_rider": 3,
}


def load_config_file(path):
    """Read system parameters from a JSON configuration file.

    The file may be a flat dictionary of parameters or contain them under a
    ``"config"`` key. Unknown keys are ignored.

    Args:
        path: Path to the JSON file.

    Returns:
        Dictionary of validated parameters.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    section = data.get("config", data)
    if not isinstance(section, dict):
        raise ValueError("'config' must be a JSON object")
    result = {}
    for key in DEFAULT_CONFIG:
        if key in section:
            value = section[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"'{key}' must be a non-negative integer")
            result[key] = value
    return result


class SystemManager:
    """Owns the global system state.

    Responsibilities: system funds, rider list (CRUD), rider ID counter,
    running flag, simulation tick and persistence.
    """

    def __init__(self, config=None):
        """Initialise globals with defaults overridden by ``config``.

        Args:
            config: Optional dictionary of parameters (see DEFAULT_CONFIG).
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.apply_config(config)
        set_value("rider_id_counter", 0)
        set_value("riders", [])
        set_value("orders", [])
        set_value("running", True)
        set_value("tick", 0)
        set_value("funds", self.config["initial_funds"])
        self._sync_config()

    def apply_config(self, config):
        """Update parameters from a dictionary, ignoring unknown keys."""
        for key, value in config.items():
            if key in DEFAULT_CONFIG:
                self.config[key] = int(value)
            else:
                logger.warning("Ignoring unknown configuration key %r", key)

    def _sync_config(self):
        """Publish configuration values to the global store."""
        for key, value in self.config.items():
            set_value(key, value)

    # ----- funds -------------------------------------------------------
    def get_funds(self):
        """Return the current system fund balance."""
        return get_value("funds")

    def adjust_funds(self, delta):
        """Add ``delta`` (may be negative) to the system funds."""
        set_value("funds", get_value("funds") + int(delta))
        return get_value("funds")

    # ----- riders ------------------------------------------------------
    def get_riders(self):
        """Return a shallow copy of the rider list."""
        return list(get_value("riders") or [])

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self):
        """Return True when funds and the rider cap allow recruitment."""
        return (self.get_funds() >= self.config["recruit_cost"]
                and len(self.get_riders()) < self.config["max_riders"])

    def recruit_rider(self):
        """Create a new idle rider at a road point and deduct the cost.

        Returns:
            The new ``Rider``, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment not possible (funds=%s, riders=%s)",
                        self.get_funds(), len(self.get_riders()))
            return None
        counter = get_value("rider_id_counter") + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter)
        get_value("riders").append(rider)
        self.adjust_funds(-self.config["recruit_cost"])
        logger.info("Recruited rider %s", counter)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders.

        Returns:
            True if removed, False otherwise.
        """
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                if rider.orders:
                    return False
                get_value("riders").remove(rider)
                return True
        return False

    # ----- simulation --------------------------------------------------
    def step(self):
        """Advance the simulation by one tick and move every rider.

        An exception raised by one rider is logged and does not stop the
        simulation for the others (error recovery).
        """
        set_value("tick", get_value("tick") + 1)
        for rider in self.get_riders():
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed to move; resetting to idle",
                                 rider.rider_id)
                rider.state = STATE_IDLE

    def is_running(self):
        """Return the running flag of the main loop."""
        return bool(get_value("running"))

    def stop(self):
        """Request the main loop to terminate."""
        set_value("running", False)

    def check_consistency(self):
        """Return a list of human-readable consistency problems."""
        problems = []
        riders = self.get_riders()
        ids = {r.rider_id for r in riders}
        for rider in riders:
            if rider.state == STATE_IDLE and rider.orders:
                problems.append(f"Rider {rider.rider_id} is idle but has orders")
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(f"Rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"Order {order.id} is held by rider {rider.rider_id} "
                        f"but references rider {order.rider_id}")
        for order in get_value("orders") or []:
            if order.status in (Order.STATUS_ASSIGNED, Order.STATUS_IN_TRANSIT) \
                    and order.rider_id not in ids:
                problems.append(f"Order {order.id} references missing rider")
        return problems

    # ----- persistence -------------------------------------------------
    def to_dict(self):
        """Return the complete system state as a JSON-serialisable dict."""
        return {
            "config": dict(self.config),
            "funds": self.get_funds(),
            "tick": get_value("tick"),
            "rider_id_counter": get_value("rider_id_counter"),
            "riders": [r.to_dict() for r in self.get_riders()],
            "orders": [o.to_dict() for o in (get_value("orders") or [])],
        }

    def save_state(self, path):
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)


def init_system(config=None):
    """Initialise the global store and create the system manager.

    Args:
        config: Optional configuration dictionary.

    Returns:
        A ready-to-use ``SystemManager``.
    """
    globalvar._init()
    return SystemManager(config)
