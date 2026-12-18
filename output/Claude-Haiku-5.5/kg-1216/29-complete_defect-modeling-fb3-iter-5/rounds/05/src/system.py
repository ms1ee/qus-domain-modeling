"""System manager: funds, rider recruitment, simulation tick and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

CONFIG_FILE = "dispatch_config.json"


def _load_config_file(path: str) -> None:
    """Apply system parameters from a JSON configuration file.

    Only keys already present in the default configuration with a matching
    value type are accepted. Errors are logged and ignored.

    Args:
        path: Path of the JSON configuration file.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return
    config = globalvar.get_value("config")
    for key, default in list(config.items()):
        if key in data and type(data[key]) is type(default):
            config[key] = data[key]
    globalvar.set_value("funds", int(config["initial_funds"]))


class SystemManager:
    """Owns the funds, the rider list, the order manager and the clock.

    All shared state lives in the ``globalvar`` store, so the properties
    below are thin accessors over it.
    """

    def __init__(self) -> None:
        """Create the system manager with an empty order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """System fund balance (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def config(self) -> Dict[str, Any]:
        """System parameters."""
        return globalvar.get_value("config")

    def add_funds(self, amount: int) -> None:
        """Add a (possibly negative) amount to the fund balance.

        Args:
            amount: Amount to add.
        """
        self.funds = self.funds + int(amount)

    def recruit_riders(self) -> List[Rider]:
        """Create riders while funds allow and the rider cap is not reached.

        Recruitment is triggered when funds are at least the recruit
        threshold; each new rider costs ``recruit_cost``.

        Returns:
            List of newly created riders (empty if none were recruited).
        """
        new_riders: List[Rider] = []
        cfg = self.config
        while self.funds >= int(cfg["recruit_threshold"]) and len(self.riders) < int(cfg["max_riders"]):
            self.funds = self.funds - int(cfg["recruit_cost"])
            self.rider_id_counter = self.rider_id_counter + 1
            rider = Rider(self.rider_id_counter, speed=int(cfg["rider_speed"]))
            self.riders.append(rider)
            new_riders.append(rider)
            logger.info("Recruited rider %s", rider.rider_id)
        return new_riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None.

        Args:
            rider_id: Identifier to look up.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False if it does not exist or
            still holds orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        return True

    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Moves every rider, settles completed orders, assigns pending orders
        and recruits riders if funds allow.

        Returns:
            Orders completed during this tick.
        """
        self.current_tick = self.current_tick + 1
        completed: List[Order] = []
        for rider in list(self.riders):
            try:
                completed.extend(rider.move())
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider %s failed during tick %s", rider.rider_id, self.current_tick)
                rider.recover()
        for order in completed:
            self._settle(order)
        self.order_manager.assign_pending()
        self.recruit_riders()
        return completed

    def run_ticks(self, count: int) -> List[Order]:
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run.

        Returns:
            All orders completed during the run.
        """
        completed: List[Order] = []
        for _ in range(count):
            completed.extend(self.tick())
        return completed

    def check_consistency(self) -> List[str]:
        """Verify internal state consistency.

        Returns:
            Human readable list of problems; empty when everything is consistent.
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("Funds is not an integer")
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("Duplicate rider identifiers detected")
        if ids and self.rider_id_counter < max(ids):
            issues.append("Rider id counter is behind existing riders")
        for rider in self.riders:
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"Rider {rider.rider_id} is outside the map")
            if rider.state not in (0, 1, 2):
                issues.append(f"Rider {rider.rider_id} has invalid state {rider.state}")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order {order.id} is held by rider {rider.rider_id} but records another rider")
                if order.status == Order.STATUS_COMPLETED:
                    issues.append(f"Completed order {order.id} still held by rider {rider.rider_id}")
        for order in self.order_manager.pending:
            if order.rider_id is not None:
                issues.append(f"Pending order {order.id} already has a rider")
        return issues

    def save_state(self, path: str) -> None:
        """Write configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": dict(self.config),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def _settle(self, order: Order) -> None:
        """Record income and payouts for a completed order.

        Args:
            order: Completed order.
        """
        self.add_funds(int(self.config["order_revenue"]) - int(self.config["rider_pay"]))
        self.order_manager.mark_completed(order)


def init_system(config_path: Optional[str] = CONFIG_FILE) -> SystemManager:
    """Initialise global state and return a ready SystemManager.

    Resets the global store, applies the optional configuration file, and
    performs the initial recruitment check.

    Args:
        config_path: Optional JSON configuration file; ignored if missing.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    if config_path and os.path.exists(config_path):
        _load_config_file(config_path)
    system = SystemManager()
    system.recruit_riders()
    return system
