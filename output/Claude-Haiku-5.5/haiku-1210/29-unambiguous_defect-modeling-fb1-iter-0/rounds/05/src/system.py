"""System-level resource management: funds, riders, simulated time and persistence."""

import json
import logging
import os

from globalvar import _init, set_value
from order import OrderManager
from rider import Rider, IDLE

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"

DEFAULT_CONFIG = {
    "initial_funds": 5000,
    "recruitment_cost": 500,
    "max_riders": 10,
    "delivery_fee": 30,
    "default_speed": 50,
}


def load_config(path):
    """Load system parameters from a JSON file.

    Unknown keys are ignored. A missing or malformed file yields an empty
    dictionary so that the defaults are used instead.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of recognised parameters.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Config file %s not found; using defaults", path)
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read config file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object", path)
        return {}
    return {key: value for key, value in data.items() if key in DEFAULT_CONFIG}


class SystemManager:
    """Core manager for funds, riders, time and the order registry.

    Attributes:
        funds (int): Current system balance (may be negative).
        rider_id_counter (int): Last issued rider ID.
        is_running (bool): Controls the main loop.
        simulated_time (int): Number of ticks elapsed.
        recruitment_cost (int): Cost deducted per recruited rider.
        max_riders (int): Upper limit on the rider count.
        delivery_fee (int): Income credited per completed delivery.
        riders (list[Rider]): Live rider list.
        order_manager (OrderManager): Order registry.
        config (dict): Effective configuration.
    """

    def __init__(self, config=None):
        """Create the system and publish its state to the global store.

        Args:
            config: Optional dictionary overriding ``DEFAULT_CONFIG`` values.
        """
        merged = dict(DEFAULT_CONFIG)
        merged.update(config or {})
        self.config = merged
        self.funds = int(merged["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.simulated_time = 0
        self.recruitment_cost = int(merged["recruitment_cost"])
        self.max_riders = int(merged["max_riders"])
        self.delivery_fee = int(merged["delivery_fee"])
        self.default_speed = int(merged["default_speed"])
        self.riders = []
        self.order_manager = OrderManager()
        self._settled = {}

        set_value("riders", self.riders)
        set_value("simulated_time", self.simulated_time)
        set_value("system", self)
        set_value("order_manager", self.order_manager)

    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new ``Rider``, or None if recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.info("Rider capacity reached (%s)", self.max_riders)
            return None
        if self.funds < self.recruitment_cost:
            logger.warning("Insufficient funds to recruit (%s < %s)",
                           self.funds, self.recruitment_cost)
            return None
        self.rider_id_counter += 1
        self.funds -= self.recruitment_cost
        rider = Rider(self.rider_id_counter, speed=self.default_speed)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def check_consistency(self) -> int:
        """Verify and repair rider state consistency.

        Returns:
            Number of riders whose state had to be corrected.
        """
        fixed = 0
        for rider in self.riders:
            if rider.sync_state():
                logger.warning("Repaired inconsistent state of rider %s", rider.rider_id)
                fixed += 1
        return fixed

    def _settle_deliveries(self) -> None:
        """Credit delivery fees for newly completed orders."""
        for rider in self.riders:
            done = len(rider.completed_orders)
            previous = self._settled.get(rider.rider_id, 0)
            if done > previous:
                self.funds += (done - previous) * self.delivery_fee
                self._settled[rider.rider_id] = done

    def tick(self) -> None:
        """Advance the simulation by one time unit."""
        self.simulated_time += 1
        set_value("simulated_time", self.simulated_time)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation alive on unexpected errors
                logger.exception("Error while moving rider %s", rider.rider_id)
        self._settle_deliveries()
        self.check_consistency()

    def stop(self) -> None:
        """Request termination of the main loop."""
        self.is_running = False

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "simulated_time": self.simulated_time,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "config": self.config,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path=None):
    """Initialise global storage and create the system manager.

    If no path is given and ``config.json`` exists in the working directory,
    it is used automatically.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised ``SystemManager``.
    """
    _init()
    if config_path is None and os.path.exists(DEFAULT_CONFIG_PATH):
        config_path = DEFAULT_CONFIG_PATH
    config = load_config(config_path) if config_path else {}
    system = SystemManager(config)
    logger.info("System initialised with funds=%s", system.funds)
    return system
