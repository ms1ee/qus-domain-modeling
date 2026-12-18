"""System manager: funds, rider recruitment, simulation clock and persistence.

Global variables managed here:
    funds (int, may be negative), riders (list of Rider), rider_id_counter,
    orders (history), pending_orders, unsettled_orders, order_id_counter,
    tick (simulated time), running (main loop control), config (parameters).

Recruitment: whenever funds are at least ``recruit_threshold`` a new idle
rider is created and ``recruit_cost`` is deducted from funds.
Income: each completed order credits ``order_fee``.
Expense: each busy rider costs ``wage_per_busy_tick`` per tick.
"""

import json
import logging
import os
from typing import Optional

import globalvar
from order import OrderManager
from order_model import ORDER_COMPLETED, ORDER_PENDING
from rider import IDLE, PICKING_UP, Rider

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 120,
    "wage_per_busy_tick": 1,
    "rider_speed": 10,
    "max_ticks_per_order": 200000,
}

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates riders, orders, funds and the simulation clock."""

    def __init__(self, config=None) -> None:
        """Initialise global state with default (or overridden) parameters.

        Args:
            config: Optional mapping overriding entries of DEFAULT_CONFIG.

        Raises:
            ValueError: If an override is invalid.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self._merge_config(config)
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("order_id_counter", 0)
        globalvar.set_value("riders", [])
        globalvar.set_value("orders", [])
        globalvar.set_value("pending_orders", [])
        globalvar.set_value("unsettled_orders", [])
        globalvar.set_value("tick", 0)
        globalvar.set_value("running", True)
        self.order_manager = OrderManager()

    # ----------------------------------------------------------------- state
    @property
    def funds(self) -> int:
        """Current system funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> list:
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> list:
        """Full order history, in creation order."""
        return globalvar.get_value("orders")

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def active_orders(self) -> list:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != ORDER_COMPLETED]

    # --------------------------------------------------------- rider CRUD
    def create_rider(self) -> Rider:
        """Create, register and return a new idle rider."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Rider %d recruited", counter)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None if it does not exist."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the rider list.

        Raises:
            ValueError: If the rider does not exist or is busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"no rider with id {rider_id}")
        if rider.orders or rider.state != IDLE:
            raise ValueError(f"rider {rider_id} is busy and cannot be removed")
        self.riders.remove(rider)
        logger.info("Rider %d removed", rider_id)
        return True

    def recruit_if_needed(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the threshold.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds >= self.config["recruit_threshold"]:
            self.funds -= self.config["recruit_cost"]
            return self.create_rider()
        return None

    # ------------------------------------------------------------- orders
    def submit_order(self, res_pos, cus_pos):
        """Create an order from user input and dispatch it immediately.

        Returns:
            Tuple (order, new_rider_added) where new_rider_added is True if a
            rider was recruited while handling this order.
        """
        new_rider = self.recruit_if_needed()
        order = self.order_manager.create_order(res_pos, cus_pos, self.current_tick)
        self.order_manager.dispatch_pending(self.current_tick)
        return order, new_rider is not None

    def run_until_order_completed(self, order, max_ticks: Optional[int] = None) -> int:
        """Advance the simulation until ``order`` is delivered.

        Returns:
            The number of ticks elapsed. Stops early if the order is pending
            and no rider exists, since no progress is possible.
        """
        limit = max_ticks or self.config["max_ticks_per_order"]
        elapsed = 0
        while order.status != ORDER_COMPLETED and elapsed < limit:
            if order.status == ORDER_PENDING and not self.riders:
                break
            self.tick()
            elapsed += 1
        return elapsed

    # --------------------------------------------------------- simulation
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Order of operations: riders move (state transitions happen here),
        completed orders are settled, pending orders are dispatched, wages
        are paid and recruitment is checked.
        """
        if not self.running:
            return
        now = self.current_tick + 1
        globalvar.set_value("tick", now)

        busy = 0
        for rider in list(self.riders):
            if rider.state != IDLE or rider.orders:
                busy += 1
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider %d failed during move", rider.rider_id)
                rider.reset_to_idle()

        self.funds += self.order_manager.settle_completed(self.config["order_fee"])
        self.order_manager.dispatch_pending(now)
        self.funds -= busy * self.config["wage_per_busy_tick"]
        self.recruit_if_needed()

    # -------------------------------------------------------- consistency
    def check_consistency(self) -> list:
        """Verify and repair internal state.

        Repairs performed: duplicate rider IDs removed, completed orders
        dropped from rider queues, riders in a busy state without orders reset
        to idle, rider IDs on orders synchronised, and assigned orders removed
        from the pending queue.

        Returns:
            Human-readable descriptions of every repair made.
        """
        issues = []

        unique = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id} removed")
                continue
            seen.add(rider.rider_id)
            unique.append(rider)
        self.riders[:] = unique

        for rider in unique:
            live = [order for order in rider.orders if order.status != ORDER_COMPLETED]
            if len(live) != len(rider.orders):
                issues.append(f"rider {rider.rider_id}: removed completed orders from queue")
                rider.orders[:] = live
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id}: rider id synchronised to {rider.rider_id}"
                    )
                    order.rider_id = rider.rider_id
            if not rider.orders and rider.state != IDLE:
                issues.append(f"rider {rider.rider_id}: state reset to idle")
                rider.reset_to_idle()
            if rider.state not in (IDLE, PICKING_UP, 2):
                issues.append(f"rider {rider.rider_id}: invalid state reset")
                rider.reset_to_idle()

        pending = globalvar.get_value("pending_orders", [])
        fixed = [order for order in pending if order.status == ORDER_PENDING]
        if len(fixed) != len(pending):
            issues.append("removed non-pending orders from dispatch queue")
            pending[:] = fixed

        for issue in issues:
            logger.warning("Consistency repair: %s", issue)
        return issues

    # ---------------------------------------------------------- persistence
    def _merge_config(self, data: dict) -> None:
        """Validate and merge recognised configuration keys."""
        for key in DEFAULT_CONFIG:
            if key not in data:
                continue
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"config '{key}' must be a non-negative integer")
            if key in ("rider_speed", "max_ticks_per_order") and value == 0:
                raise ValueError(f"config '{key}' must be greater than zero")
            self.config[key] = value

    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        The file may either be a flat object of parameters or contain them
        under a ``"config"`` key.

        Returns:
            True when the configuration was loaded.

        Raises:
            OSError, ValueError: If the file cannot be read or is invalid.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        params = data.get("config", data)
        if not isinstance(params, dict):
            raise ValueError("'config' entry must be a JSON object")
        self._merge_config(params)
        logger.info("Configuration loaded from %s", path)
        return True

    def save_state(self, path: str) -> str:
        """Write configuration, funds, riders and order history as JSON.

        Returns:
            The path written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and create the system manager.

    Resets the global variable store, optionally loads configuration from
    ``config_path`` (missing or invalid files fall back to defaults), and
    performs the initial rider recruitment.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    manager = SystemManager()
    if config_path and os.path.exists(config_path):
        try:
            manager.load_config(config_path)
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring configuration %s: %s", config_path, exc)
    manager.recruit_if_needed()
    return manager
