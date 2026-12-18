"""System management: funds, rider lifecycle, dispatch, ticks and persistence.

:class:`SystemManager` is the core controller. It owns the shared state held
in :mod:`globalvar` (funds, riders, rider id counter, running flag, tick) and
drives the simulation one tick at a time.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

import globalvar
from config import DEFAULT_CONFIG, load_config
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders, dispatching and the simulation clock.

    Attributes:
        config: Active configuration parameters.
        order_manager: The OrderManager handling all orders.
    """

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        """Initialise the system state in the global store.

        Args:
            config: Optional parameter overrides merged over DEFAULT_CONFIG.
        """
        cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        globalvar.set_value("config", cfg)
        globalvar.set_value("funds", int(cfg["initial_funds"]))
        globalvar.set_value("is_running", True)
        globalvar.set_value("current_tick", 0)
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("riders", [])
        self.order_manager = OrderManager()

    # ----- shared state accessors -------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @property
    def riders(self) -> list[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    # ----- rider lifecycle --------------------------------------------
    def idle_rider_count(self) -> int:
        """Return the number of riders that are available for new orders."""
        return sum(1 for rider in self.riders if rider.is_available())

    def create_rider(self) -> Rider:
        """Create a new rider at the default start point and register it.

        Returns:
            The newly created Rider with a fresh, unique id.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Rider #%d recruited", new_id)
        return rider

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a new rider if the recruitment conditions are met.

        Conditions: funds >= recruit_fund_threshold and the number of pending
        orders exceeds the number of idle riders. The recruitment cost is
        deducted from funds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no rider was recruited.
        """
        if self.funds < int(self.config["recruit_fund_threshold"]):
            return None
        if pending_count <= self.idle_rider_count():
            return None
        self.funds = self.funds - int(self.config["recruit_cost"])
        return self.create_rider()

    def remove_rider(self, rider_id: int) -> bool:
        """Remove a rider that has no active orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.active_orders():
                    logger.warning("Rider #%d still has active orders", rider_id)
                    return False
                self.riders.remove(rider)
                logger.info("Rider #%d removed", rider_id)
                return True
        return False

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ----- dispatching and simulation ---------------------------------
    def dispatch_pending(self) -> list[tuple[Order, Rider]]:
        """Assign every pending order to a rider, recruiting when needed.

        For each pending order a rider is recruited if the recruitment
        conditions hold, and then the best rider is selected and the order is
        appended to that rider's order list.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assignments: list[tuple[Order, Rider]] = []
        while True:
            pending = self.order_manager.pending_orders()
            if not pending:
                break
            self.maybe_recruit(len(pending))
            order = pending[0]
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning("No rider available for order #%d", order.id)
                break
            self.order_manager.assign(order, rider)
            assignments.append((order, rider))
        return assignments

    def tick(self) -> int:
        """Advance the simulation by one time unit.

        Increments the clock, dispatches pending orders and moves every rider.

        Returns:
            The new current tick.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            rider.move()
        return self.current_tick

    # ----- consistency and persistence --------------------------------
    def check_consistency(self) -> list[str]:
        """Detect and repair inconsistent state after an unexpected error.

        Returns:
            Human-readable descriptions of the repairs performed.
        """
        fixes: list[str] = []
        if not isinstance(globalvar.get_value("funds"), int):
            globalvar.set_value("funds", int(self.config["initial_funds"]))
            fixes.append("funds reset to configured initial value")
        seen: set[int] = set()
        unique: list[Rider] = []
        for rider in self.riders:
            if rider.rider_id in seen:
                fixes.append(f"duplicate rider #{rider.rider_id} dropped")
                continue
            seen.add(rider.rider_id)
            unique.append(rider)
            if rider.current_order is None and rider.state != STATE_IDLE:
                rider.state = STATE_IDLE
                rider.special_case = False
                fixes.append(f"rider #{rider.rider_id} reset to idle")
        globalvar.set_value("riders", unique)
        for message in fixes:
            logger.warning("Consistency repair: %s", message)
        return fixes

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": self.config,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("System state saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and create the system controller.

    Resets the global store to its defaults, loads the optional JSON
    configuration, and returns a ready-to-use SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    return SystemManager(config)
