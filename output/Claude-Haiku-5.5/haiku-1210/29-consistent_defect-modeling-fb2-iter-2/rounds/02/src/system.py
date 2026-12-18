"""System-level coordination: funds, rider pool, clock and persistence."""

import json
import logging
import os
from typing import List, Optional, Tuple

import globalvar
from constants import DEFAULT_CONFIG_PATH, DEFAULT_SETTINGS
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns the funds, the rider pool, the clock and the order manager.

    Values are backed by :mod:`globalvar` so every module sees the same state.
    """

    def __init__(self) -> None:
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Properties backed by globalvar
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Mutable list of all riders."""
        return globalvar.get_value("riders", [])

    @property
    def current_time(self) -> int:
        """Simulation clock in ticks."""
        return int(globalvar.get_value("current_time", 0))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    # ------------------------------------------------------------------
    # Rider management (CRUD)
    # ------------------------------------------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Return the number of riders without unfinished orders."""
        return sum(1 for r in self.riders if r.is_idle())

    def create_rider(self) -> Rider:
        """Create a rider with an auto-incremented ID and add it to the pool."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the pool.

        Returns:
            True if removed, False if the rider is missing or busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def try_recruit(self) -> List[Rider]:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            List of newly created riders.
        """
        min_funds = globalvar.get_setting("recruit_min_funds")
        cost = globalvar.get_setting("recruit_cost")
        recruited: List[Rider] = []
        while (self.funds >= min_funds
               and len(self.order_manager.pending_orders)
               > self.idle_rider_count()):
            self.funds -= cost
            recruited.append(self.create_rider())
        return recruited

    def dispatch_pending(self) -> Tuple[List[Rider], List[Tuple[Order, Rider]]]:
        """Recruit if needed and assign every assignable pending order.

        Returns:
            Tuple of (new riders, list of (order, rider) assignments).
        """
        recruited = self.try_recruit()
        assigned: List[Tuple[Order, Rider]] = []
        for order in list(self.order_manager.pending_orders):
            rider = self.order_manager.assign_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return recruited, assigned

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Steps: increment the clock, dispatch pending orders, then move every
        rider.  Exceptions from a single rider are logged and do not stop the
        other riders (error recovery).
        """
        globalvar.set_value("current_time", self.current_time + 1)
        try:
            self.dispatch_pending()
        except Exception:  # pragma: no cover - defensive
            logger.exception("Dispatch failed at tick %d", self.current_time)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive
                logger.exception("Rider %d failed to move", rider.rider_id)

    def has_unfinished_work(self) -> bool:
        """Return True while pending or in-progress orders exist."""
        if self.order_manager.pending_orders:
            return True
        return any(r.active_orders() for r in self.riders)

    def run_until_done(self, max_ticks: int) -> int:
        """Tick until all orders finish or ``max_ticks`` is reached.

        Returns:
            Number of ticks executed.
        """
        ticks = 0
        while self.has_unfinished_work() and ticks < max_ticks:
            self.tick()
            ticks += 1
        return ticks

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write settings, riders and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "settings": dict(globalvar.get_value("settings", {})),
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
            "pending_order_ids": [o.id for o in
                                  self.order_manager.pending_orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def load_settings(path: str) -> None:
    """Apply overrides from a JSON configuration file.

    Only keys listed in ``DEFAULT_SETTINGS`` are accepted; invalid values are
    logged and ignored so the defaults remain in effect.

    Args:
        path: Path to the JSON configuration file.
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
    settings = globalvar.get_value("settings")
    for key in DEFAULT_SETTINGS:
        if key not in data:
            continue
        try:
            value = int(data[key])
        except (TypeError, ValueError):
            logger.warning("Invalid value for %s: %r", key, data[key])
            continue
        if value < 0 or (key == "rider_speed" and value == 0):
            logger.warning("Out-of-range value for %s: %d", key, value)
            continue
        settings[key] = value


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Sets funds to 1000, an empty rider list, rider counter 0, running state
    True, and clock 0.  If ``config_path`` is given (or ``config.json`` exists
    in the working directory) its overrides are applied first.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    if config_path is None and os.path.exists(DEFAULT_CONFIG_PATH):
        config_path = DEFAULT_CONFIG_PATH
    if config_path:
        load_settings(config_path)
    globalvar.set_value("funds", int(globalvar.get_setting("initial_funds")))
    logger.info("System initialised with funds=%d",
                globalvar.get_value("funds"))
    return SystemManager()
