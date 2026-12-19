"""System-level management: funds, rider recruitment, tick processing, and
persistence.

Economic model (configurable through the JSON configuration file):
    - Each completed delivery adds ``delivery_fee`` and pays ``rider_pay``.
    - Recruiting a rider costs ``rider_cost``.
    - A rider is recruited automatically while funds are at least
      ``recruit_threshold``.
"""

import json
import logging
import os

import globalvar
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 0,
    "recruit_threshold": 300,
    "rider_cost": 300,
    "delivery_fee": 120,
    "rider_pay": 40,
    "rider_speed": 50,
}
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"


class SystemManager:
    """Core manager for funds, riders, and the simulation clock.

    Attributes:
        config: Effective system parameters.
        order_manager: OrderManager used for order handling.
    """

    def __init__(self, config=None):
        """Create the manager and initialize global funds.

        Args:
            config: Optional dictionary of parameter overrides.

        Raises:
            ValueError: If a parameter is invalid.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        for key in DEFAULT_CONFIG:
            try:
                self.config[key] = int(self.config[key])
            except (TypeError, ValueError):
                raise ValueError(f"config value for '{key}' must be an integer") from None
        if self.config["rider_speed"] <= 0:
            raise ValueError("rider_speed must be positive")
        if self.config["rider_cost"] <= 0:
            raise ValueError("rider_cost must be positive")
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", self.config["initial_funds"])
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _change_funds(self, delta):
        """Adjust the fund balance by ``delta``."""
        globalvar.set_value("funds", self.funds + int(delta))

    def add_rider(self):
        """Create a new idle rider and charge the recruitment cost.

        Returns:
            The new Rider.
        """
        rider_id = globalvar.next_counter("rider_id_counter")
        rider = Rider(rider_id, speed=self.config["rider_speed"])
        self.riders.append(rider)
        self._change_funds(-self.config["rider_cost"])
        logger.info("Recruited rider #%s", rider_id)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Returns:
            List of newly created riders (may be empty).
        """
        new_riders = []
        while self.funds >= self.config["recruit_threshold"]:
            new_riders.append(self.add_rider())
        return new_riders

    def tick(self):
        """Advance the whole system by one simulated tick.

        Moves every rider, settles completed deliveries, recruits riders when
        funds allow, and assigns queued orders.

        Returns:
            List of Order objects completed during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        completed = []
        for rider in list(self.riders):
            try:
                done = rider.move()
            except Exception:
                logger.exception("Error while moving rider #%s", rider.rider_id)
                rider.recover()
                continue
            for order in done:
                self._change_funds(self.config["delivery_fee"] - self.config["rider_pay"])
                completed.append(order)
        self.check_recruitment()
        self.order_manager.assign_pending()
        return completed

    def check_consistency(self):
        """Verify internal state consistency.

        Returns:
            List of human-readable problem descriptions. Empty means OK.
        """
        issues = []
        size = PathPlanner.MAP_SIZE
        for rider in self.riders:
            if rider.state != Rider.IDLE and not rider.orders:
                issues.append(f"Rider #{rider.rider_id} is {rider.state_name} with no orders")
            if not (0 <= rider.x <= size and 0 <= rider.y <= size):
                issues.append(f"Rider #{rider.rider_id} is outside the map")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order #{order.id} is held by rider #{rider.rider_id} "
                                  f"but records rider #{order.rider_id}")
                if order.status == Order.COMPLETED:
                    issues.append(f"Completed order #{order.id} is still on rider #{rider.rider_id}")
        return issues

    def repair(self):
        """Recover every rider to a consistent state after an error."""
        for rider in self.riders:
            rider.recover()
        logger.info("System state repaired")

    def snapshot(self):
        """Build a JSON-serializable snapshot of the system.

        Returns:
            Dictionary with configuration, funds, riders, and order history.
        """
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.all_orders()],
            "pending_order_ids": [order.id for order in self.order_manager.pending_orders()],
        }

    def save_state(self, path=None):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination path. Defaults to ``dispatch_state.json``.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or STATE_FILE
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def load_config_file(path):
    """Load system parameter overrides from a JSON file.

    The file may be a flat object or contain a ``"config"`` object. Unknown
    keys are ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of recognized overrides (empty on error).
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        return {}
    source = data.get("config", data)
    if not isinstance(source, dict):
        return {}
    return {key: value for key, value in source.items() if key in DEFAULT_CONFIG}


def init_system():
    """Initialize global state and create the system manager.

    Resets the global variables, loads the optional configuration file, and
    creates the SystemManager with its default funds.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    config = load_config_file(CONFIG_FILE) if os.path.exists(CONFIG_FILE) else {}
    return SystemManager(config)
