"""System initialisation, configuration and simulation clock.

``SystemManager`` owns the funds, the rider list (through the global
variable registry), the rider ID counter, the running flag, the simulated
tick and the order manager. ``init_system`` builds a fresh system instance.
"""

import json
import logging
import os
import random

import globalvar
from grid_map import GridMap
from order_manager import OrderManager
from rider import STATE_IDLE, Rider
from order_model import ACTIVE_STATUSES

logger = logging.getLogger("fooddispatch.system")

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "rider_recruitment_cost": 200,
    "max_riders": 10,
    "operating_cost_per_busy_rider": 1,
    "delivery_fee": 30,
    "min_speed": 50,
    "max_speed": 100,
    "random_seed": None,
}


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to the JSON configuration file.

    Returns:
        Dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or CONFIG_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]
    except FileNotFoundError:
        logger.info("config file %s not found, using defaults", path)
    except (OSError, ValueError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
    return config


class SystemManager:
    """Core coordinator for funds, riders, time and orders."""

    def __init__(self, config):
        """Create the system manager from configuration values.

        Args:
            config: Dictionary as returned by ``load_config``.
        """
        self.funds = int(config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.rider_recruitment_cost = int(config["rider_recruitment_cost"])
        self.max_riders = int(config["max_riders"])
        self.operating_cost = int(config["operating_cost_per_busy_rider"])
        self.delivery_fee = int(config["delivery_fee"])
        self.min_speed = int(config["min_speed"])
        self.max_speed = int(config["max_speed"])
        self.grid_map = GridMap()
        self.order_manager = OrderManager(self)
        self._paid_order_ids = set()
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])
        globalvar.set_value("tick", 0)

    @property
    def riders(self):
        """Return the list of riders held in the global registry."""
        return globalvar.get_value("riders")

    def can_recruit(self):
        """Return True if a new rider may be recruited now.

        Returns:
            True when funds cover the cost and the rider cap is not reached.
        """
        return self.funds >= self.rider_recruitment_cost and \
            len(self.riders) < self.max_riders

    def recruit_rider(self):
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The new ``Rider``, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        self.rider_id_counter += 1
        new_rider = Rider(self.rider_id_counter, self.min_speed,
                          self.max_speed)
        self.funds -= self.rider_recruitment_cost
        self.riders.append(new_rider)
        logger.info("recruited rider %d", new_rider.rider_id)
        return new_rider

    def advance_tick(self):
        """Advance the simulation by one unit of time.

        Updates the clock, moves every rider, charges operating costs, pays
        delivery fees and retries queued orders. Errors in one rider are
        logged and that rider is recovered so the simulation keeps running.
        """
        self.current_tick += 1
        globalvar.set_value("tick", self.current_tick)
        busy = 0
        for rider in list(self.riders):
            if rider.state != STATE_IDLE:
                busy += 1
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation alive
                logger.exception("error moving rider %d", rider.rider_id)
                rider.recover()
        self.funds -= busy * self.operating_cost
        self._settle_deliveries()
        try:
            self.order_manager.retry_pending()
        except Exception:  # noqa: BLE001
            logger.exception("error retrying pending orders")

    def _settle_deliveries(self):
        """Pay the delivery fee once for each newly completed order."""
        for order in self.order_manager.orders:
            if order.status == "completed" and \
                    order.id not in self._paid_order_ids:
                self._paid_order_ids.add(order.id)
                self.funds += self.delivery_fee

    def check_consistency(self):
        """Check internal state for inconsistencies.

        Returns:
            List of human-readable issue descriptions (empty if healthy).
        """
        issues = []
        rider_ids = set()
        for rider in self.riders:
            rider_ids.add(rider.rider_id)
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} not bound to rider "
                        f"{rider.rider_id}")
        for order in self.order_manager.orders:
            if order.status in ACTIVE_STATUSES and \
                    order.rider_id not in rider_ids:
                issues.append(f"order {order.id} has no valid rider")
        return issues

    def save_state(self, path):
        """Write the current state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)


def init_system(config_path=None):
    """Initialise global variables and create a ``SystemManager``.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A new ``SystemManager`` instance.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    if config.get("random_seed") is not None:
        random.seed(config["random_seed"])
    return SystemManager(config)
