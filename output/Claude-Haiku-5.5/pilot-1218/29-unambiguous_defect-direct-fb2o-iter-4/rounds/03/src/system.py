"""System initialization, rider recruitment and simulation clock."""

import json
import logging

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 5000,
    "rider_cost": 800,
    "min_riders": 2,
    "max_riders": 30,
    "delivery_fee": 300,
    "operating_cost_per_rider": 1,
    "max_orders_per_rider": 3,
    "load_penalty": 150,
    "save_file": "dispatch_state.json",
}

_manager = None


class SystemManager:
    """Core manager for funds, riders and the running state.

    Args:
        config (dict | None): Overrides for ``DEFAULT_CONFIG``.
    """

    def __init__(self, config=None):
        """Initialize global variables with default parameters.

        Args:
            config (dict | None): Optional parameter overrides.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        globalvar.set_value("riders", [])
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("running", True)
        globalvar.set_value("time", 0)
        globalvar.set_value("orders", [])

    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds") or 0

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """Live list of riders."""
        return globalvar.get_value("riders")

    @property
    def orders(self):
        """Live list of orders."""
        return globalvar.get_value("orders")

    @property
    def time(self):
        """Current simulated tick."""
        return globalvar.get_value("time") or 0

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Request the main loop to stop.

        Returns:
            None
        """
        globalvar.set_value("running", False)

    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        Returns:
            Rider | None: The new rider, or None if recruitment is impossible.
        """
        if len(self.riders) >= int(self.config["max_riders"]):
            return None
        cost = int(self.config["rider_cost"])
        if self.funds < cost:
            return None
        self.funds = self.funds - cost
        new_id = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("recruited rider %d, funds now %d", new_id, self.funds)
        return rider

    def ensure_minimum_riders(self):
        """Recruit riders until the configured minimum is reached.

        Returns:
            None
        """
        while len(self.riders) < int(self.config["min_riders"]):
            if self.recruit_rider() is None:
                break

    def tick(self):
        """Advance the simulation by one unit of time.

        Returns:
            None
        """
        globalvar.set_value("time", self.time + 1)
        self.funds = self.funds - int(self.config["operating_cost_per_rider"]) * len(self.riders)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:
                logger.exception("rider %d failed during tick", rider.rider_id)
                rider.recover()
        self.ensure_minimum_riders()

    def check_consistency(self):
        """Verify internal state consistency.

        Returns:
            list[str]: Descriptions of detected problems (empty if healthy).
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append("duplicate rider id %d" % rider.rider_id)
            seen.add(rider.rider_id)
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append("rider %d out of bounds" % rider.rider_id)
            if rider.state == 0 and rider.orders:
                issues.append("rider %d idle with orders" % rider.rider_id)
            if rider.state != 0 and not rider.orders:
                issues.append("rider %d busy without orders" % rider.rider_id)
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append("order %d not linked to rider %d"
                                  % (order.id, rider.rider_id))
                if order.status == "completed":
                    issues.append("completed order %d still assigned" % order.id)
        return issues

    def to_dict(self):
        """Build a JSON-compatible snapshot of the system.

        Returns:
            dict: Funds, time, configuration, riders and orders.
        """
        return {
            "funds": self.funds,
            "time": self.time,
            "config": self.config,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.orders],
        }

    def save_state(self, path=None):
        """Persist the system snapshot as JSON.

        Args:
            path (str | None): Destination file; defaults to config ``save_file``.

        Returns:
            str: Path that was written.
        """
        path = path or self.config["save_file"]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)
        return path

    @staticmethod
    def load_config(path):
        """Load system parameter overrides from a JSON file.

        Args:
            path (str): Path to the configuration file.

        Returns:
            dict: Parameter overrides.

        Raises:
            ValueError: If the file does not contain a JSON object.
            OSError: If the file cannot be read.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return data


def init_system(config=None):
    """Initialize global state, funds, riders and the system manager.

    Args:
        config (dict | None): Optional parameter overrides.

    Returns:
        SystemManager: The initialized manager.
    """
    global _manager
    globalvar._init()
    _manager = SystemManager(config)
    _manager.ensure_minimum_riders()
    logger.info("system initialised with %d riders", len(_manager.riders))
    return _manager


def get_manager():
    """Return the active system manager.

    Returns:
        SystemManager: The manager created by ``init_system``.

    Raises:
        RuntimeError: If the system has not been initialized.
    """
    if _manager is None:
        raise RuntimeError("System not initialised; call init_system() first")
    return _manager
