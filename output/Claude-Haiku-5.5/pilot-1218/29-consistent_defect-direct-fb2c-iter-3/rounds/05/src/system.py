"""System-level management: initialization, funds, recruitment, and time."""

import json
import logging
import os

import globalvar
from globalvar import get_value, set_value
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
    "rider_speed": 20,
    "rider_start": [400, 400],
    "state_file": "dispatch_state.json",
    "log_file": "dispatch.log",
}


def load_config(path=None):
    """Load system parameters from a JSON configuration file.

    Missing or unreadable files fall back to ``DEFAULT_CONFIG``.

    Args:
        path: Optional path to a JSON file. Defaults to src/config.json.

    Returns:
        A dictionary with all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or CONFIG_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("No config file at %s; using defaults.", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]
    return config


def init_system(config_path=None):
    """Reset global state and initialize core system parameters.

    Sets funds, empty rider list, rider ID counter, running flag, tick
    counter, and order lists.

    Args:
        config_path: Optional path to a configuration file.
    """
    globalvar._init()
    config = load_config(config_path)
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    set_value("orders", [])
    set_value("pending_orders", [])
    logger.info("System initialized with funds=%s", config["initial_funds"])


class SystemManager:
    """Manages system funds, rider recruitment, simulated time, and state."""

    def __init__(self):
        """Bind to the global store and load configuration."""
        config = get_value("config")
        self.config = config if config else dict(DEFAULT_CONFIG)

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def riders(self):
        """The live list of Rider objects."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def is_running(self):
        """Return the main loop control flag."""
        return bool(get_value("running", False))

    def stop(self):
        """Request that the main loop terminate."""
        set_value("running", False)

    def idle_rider_count(self):
        """Return the number of riders that are idle and unassigned."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def _next_rider_id(self):
        """Increment and return the rider ID counter."""
        counter = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", counter)
        return counter

    def create_rider(self):
        """Create a rider at the configured start location.

        Returns:
            The newly created Rider.
        """
        rider_id = self._next_rider_id()
        start_x, start_y = self.config["rider_start"]
        rider = Rider(rider_id, x=start_x, y=start_y, speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider_id)
        return rider

    def recruit_if_needed(self, pending_count):
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider if one was recruited, otherwise None.
        """
        if self.funds < int(self.config["recruit_min_funds"]):
            return None
        if pending_count <= self.idle_rider_count():
            return None
        self.funds = self.funds - int(self.config["recruit_cost"])
        return self.create_rider()

    def advance(self, ticks=1):
        """Advance simulated time, moving every rider each tick.

        Args:
            ticks: Number of ticks to simulate.

        Returns:
            Number of orders completed during these ticks.
        """
        delivered = 0
        for _ in range(ticks):
            tick = int(get_value("tick", 0)) + 1
            set_value("tick", tick)
            for rider in list(self.riders):
                rider.move()
            delivered += sum(
                1 for order in get_value("orders", []) if order.completed_tick == tick
            )
        return delivered

    def repair_state(self):
        """Check and repair inconsistent rider states.

        Returns:
            List of human-readable descriptions of repairs made.
        """
        issues = []
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state != Rider.IDLE and not active:
                issues.append(f"Rider {rider.rider_id}: state reset to idle (no active orders)")
                rider.state = Rider.IDLE
                rider.path = []
            elif rider.state == Rider.IDLE and active:
                head = active[0]
                if head.status == Order.PICKING_UP:
                    rider.state = Rider.PICKING_UP
                    issues.append(f"Rider {rider.rider_id}: restored picking-up state")
                elif head.status == Order.DELIVERING:
                    rider.state = Rider.DELIVERING
                    issues.append(f"Rider {rider.rider_id}: restored delivering state")
        pending = get_value("pending_orders", [])
        cleaned = [order for order in pending if order.status == Order.PENDING]
        if len(cleaned) != len(pending):
            issues.append("Pending order queue cleaned of non-pending entries")
            set_value("pending_orders", cleaned)
        return issues

    def to_dict(self):
        """Return a JSON-serializable snapshot of the system."""
        riders = []
        for rider in self.riders:
            riders.append({
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "speed": rider.speed,
                "state": rider.state,
                "special_case": rider.special_case,
                "order_ids": [order.id for order in rider.orders],
                "log": rider.log,
            })
        return {
            "tick": int(get_value("tick", 0)),
            "funds": self.funds,
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "config": self.config,
            "riders": riders,
            "orders": [order.to_dict() for order in get_value("orders", [])],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2, default=str)
        logger.info("State saved to %s", path)
