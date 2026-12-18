"""System initialisation and the central SystemManager.

The SystemManager owns the fund balance, the rider list, the simulated
clock and the order manager. Each call to :meth:`SystemManager.tick`
represents one unit of simulated time.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "hire_cost": 300,
    "order_fee": 120,
    "rider_speed": 100,
    "max_ticks": 5000,
    "state_file": "dispatch_state.json",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Invalid or unknown entries are reported in the log and ignored.

    Args:
        path: Path of the JSON configuration file. May be None or missing.

    Returns:
        A complete configuration dictionary.
    """
    config = dict(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return config
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key '%s'", key)
            continue
        default = DEFAULT_CONFIG[key]
        if isinstance(default, int):
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                config[key] = value
            else:
                logger.warning("Invalid value for '%s'; using default", key)
        elif isinstance(value, str) and value:
            config[key] = value
    return config


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock.

    Attributes:
        config: Active system parameters.
        funds: Current fund balance (may be negative).
        riders: Dynamic list of riders.
        rider_id_counter: Last rider ID issued.
        is_running: Main-loop control flag.
        simulated_time: Number of ticks elapsed.
        order_manager: Order creation and assignment helper.
        pending_orders: Orders waiting for a rider.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create the manager and recruit the first rider if funds allow.

        Args:
            config: System parameters (see :data:`DEFAULT_CONFIG`).
        """
        self.config: Dict[str, Any] = dict(config)
        self.funds: int = int(self.config["initial_funds"])
        self.riders: List[Rider] = []
        globalvar.set_value("riders", self.riders)
        self.rider_id_counter: int = 0
        self.is_running: bool = True
        self.simulated_time: int = 0
        self.order_manager = OrderManager()
        self.pending_orders: List[Order] = []
        self.check_recruitment()
        self._sync_globals()

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def add_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID.

        Returns:
            The created rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no assigned orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    logger.warning("Rider %d still has orders", rider_id)
                    return False
                self.riders.remove(rider)
                logger.info("Rider %d removed", rider_id)
                return True
        return False

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the hiring threshold.

        The hiring cost is deducted from funds so that recruitment does not
        repeat indefinitely.

        Returns:
            The new rider, or None if no rider was recruited.
        """
        threshold = int(self.config["hire_cost"])
        if self.funds >= threshold:
            self.funds -= threshold
            rider = self.add_rider()
            self._sync_globals()
            return rider
        return None

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(
        self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]
    ) -> Tuple[Order, Optional[Rider], bool]:
        """Create an order, recruit if needed and assign it.

        Args:
            res_pos: Restaurant coordinates.
            cus_pos: Customer coordinates.

        Returns:
            Tuple of (order, assigned rider or None, new rider added flag).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_rider = self.check_recruitment()
        rider = self.order_manager.assign(order)
        if rider is None:
            self.pending_orders.append(order)
        self._sync_globals()
        return order, rider, new_rider is not None

    def _assign_pending(self) -> None:
        """Try to assign queued orders to riders."""
        for order in list(self.pending_orders):
            if self.order_manager.assign(order) is not None:
                self.pending_orders.remove(order)

    def has_pending_work(self) -> bool:
        """Return True while any order is queued or being executed."""
        if self.pending_orders:
            return True
        return any(rider.orders for rider in self.riders)

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> List[Order]:
        """Advance the whole system by one unit of simulated time.

        Returns:
            Orders completed during this tick.
        """
        self.simulated_time += 1
        self._sync_globals()
        completed: List[Order] = []
        for rider in list(self.riders):
            try:
                completed.extend(rider.move())
            except Exception:  # noqa: BLE001 - recovery requirement
                logger.exception("Error moving rider %d", rider.rider_id)
                rider.recover()
        for order in completed:
            self.funds += int(self.config["order_fee"])
            self.order_manager.record_completion(order)
        self._assign_pending()
        self.check_recruitment()
        self._sync_globals()
        return completed

    def run_until_done(self, max_ticks: Optional[int] = None) -> Tuple[int, List[Order]]:
        """Run ticks until all orders are finished or the limit is reached.

        Args:
            max_ticks: Maximum ticks to simulate (defaults to config value).

        Returns:
            Tuple of (ticks simulated, completed orders).
        """
        limit = int(max_ticks or self.config["max_ticks"])
        ticks = 0
        completed_all: List[Order] = []
        while ticks < limit and self.has_pending_work():
            if not self.riders and self.funds < int(self.config["hire_cost"]):
                logger.warning("Insufficient funds to recruit riders")
                break
            completed_all.extend(self.tick())
            ticks += 1
        return ticks, completed_all

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: Optional[str] = None) -> bool:
        """Persist configuration, riders and order history as JSON.

        Args:
            path: Target file; defaults to the configured state file.

        Returns:
            True when the file was written successfully.
        """
        target = path or str(self.config["state_file"])
        data = {
            "config": self.config,
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
            "pending_order_ids": [order.order_id for order in self.pending_orders],
        }
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", target, exc)
            return False
        logger.info("State saved to %s", target)
        return True

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        self.is_running = False
        self._sync_globals()

    def _sync_globals(self) -> None:
        """Mirror mutable system values into the global variable store."""
        globalvar.set_value("funds", self.funds)
        globalvar.set_value("rider_id_counter", self.rider_id_counter)
        globalvar.set_value("is_running", self.is_running)
        globalvar.set_value("simulated_time", self.simulated_time)


def init_system(config: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global variables and create the system manager.

    Args:
        config: Optional overrides for :data:`DEFAULT_CONFIG`.

    Returns:
        The initialised :class:`SystemManager`.
    """
    merged = dict(DEFAULT_CONFIG)
    if config:
        merged.update(config)
    globalvar._init()
    globalvar.set_value("config", merged)
    manager = SystemManager(merged)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
