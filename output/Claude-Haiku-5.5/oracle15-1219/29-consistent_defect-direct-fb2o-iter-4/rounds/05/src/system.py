"""System-level management: funds, rider recruitment, dispatch and ticks.

Each call to ``SystemManager.step`` advances the simulation by one tick:
recruitment is checked, pending orders are dispatched, every rider moves,
and the system state is verified.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from config import DEFAULT_CONFIG
from order import OrderManager
from order_model import ACTIVE_STATUSES, STATUS_CREATED, Order
from rider import IDLE, STATE_NAMES, Rider

logger = logging.getLogger("dispatch.system")

MAP_LIMIT = 800


def init_system(config: Optional[Dict[str, Any]] = None) -> None:
    """Initialise global state for a new simulation.

    Resets the global store, applies configuration overrides, and sets
    system funds (default 1000), an empty rider list, counters to 0, the
    running flag to True, and the tick to 0.

    Args:
        config: Optional configuration overrides (see ``config.DEFAULT_CONFIG``).
    """
    globalvar._init()
    settings = dict(DEFAULT_CONFIG)
    if config:
        settings.update(config)
    globalvar.set_value("config", settings)
    globalvar.set_value("funds", int(settings["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    logger.info("System initialised with funds=%s", settings["initial_funds"])


class SystemManager:
    """Manages funds, riders, orders and the simulation tick loop."""

    def __init__(self) -> None:
        """Create the manager using the global configuration and order manager."""
        self.orders = OrderManager()
        self.config: Dict[str, Any] = globalvar.get_value("config") or dict(DEFAULT_CONFIG)

    # ----- accessors -------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def idle_rider_count(self) -> int:
        """Return the number of riders with no active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def pending_order_count(self) -> int:
        """Return the number of orders not yet assigned."""
        return len(self.orders.pending_orders())

    # ----- recruitment -----------------------------------------------------
    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds allow.

        Deducts the recruitment cost from funds and creates a rider with an
        auto-incremented ID at the configured start location.

        Returns:
            The new ``Rider``, or ``None`` if funds are below the minimum.
        """
        minimum = int(self.config.get("recruit_min_funds", 300))
        cost = int(self.config.get("recruit_cost", 500))
        if self.funds < minimum:
            logger.info("Recruitment skipped: funds %s below %s", self.funds, minimum)
            return None
        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        globalvar.set_value("funds", self.funds - cost)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider #%s (funds now %s)", new_id, self.funds)
        return rider

    def ensure_capacity(self) -> int:
        """Recruit riders while pending orders exceed idle riders and funds allow.

        Returns:
            Number of riders recruited.
        """
        added = 0
        while self.pending_order_count() > self.idle_rider_count():
            if self.recruit_rider() is None:
                break
            added += 1
        return added

    # ----- orders ----------------------------------------------------------
    def create_order(self, coords: Sequence[int]) -> Tuple[Order, bool]:
        """Create an order, recruit a rider if needed, and dispatch it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            ``(order, new_rider_added)``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.orders.create_order(coords)
        added = self.ensure_capacity() > 0
        self.dispatch()
        return order, added

    def dispatch(self) -> List[Tuple[Order, Rider]]:
        """Assign all pending orders to the best available riders.

        Returns:
            The ``(order, rider)`` pairs assigned in this call.
        """
        return self.orders.assign_pending()

    # ----- simulation ------------------------------------------------------
    def step(self) -> None:
        """Advance the simulation by one tick.

        Order of operations: increment the tick, recruit if needed, dispatch
        pending orders, move every rider (with per-rider error recovery), and
        run consistency checks.
        """
        globalvar.set_value("tick", self.tick + 1)
        try:
            self.ensure_capacity()
            self.dispatch()
        except Exception:  # pragma: no cover - defensive
            logger.exception("Dispatch failed at tick %s", self.tick)

        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:
                logger.exception("Rider #%s failed; recovering", rider.rider_id)
                self._recover_rider(rider)

        for problem in self.check_consistency():
            logger.warning(problem)

    @staticmethod
    def _recover_rider(rider: Rider) -> None:
        """Reset a rider to a consistent state after an unexpected error."""
        rider.state = IDLE
        rider.special_case = False
        for order in rider.active_orders():
            order.status = "assigned"

    def check_consistency(self) -> List[str]:
        """Verify system state and repair simple inconsistencies.

        Returns:
            A list of human-readable problem descriptions (empty if healthy).
        """
        problems: List[str] = []
        if not isinstance(globalvar.get_value("funds"), int):
            problems.append("System funds is not an integer; resetting to 0.")
            globalvar.set_value("funds", 0)

        for rider in self.riders:
            if rider.state not in STATE_NAMES:
                problems.append(f"Rider #{rider.rider_id} had invalid state {rider.state}; reset.")
                rider.state = IDLE
            if not (0 <= rider.x <= MAP_LIMIT and 0 <= rider.y <= MAP_LIMIT):
                problems.append(f"Rider #{rider.rider_id} is outside the map at {rider.position}.")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"Order #{order.id} is listed by rider #{rider.rider_id} "
                        f"but assigned to rider #{order.rider_id}."
                    )

        for order in globalvar.get_value("orders", []) or []:
            if order.status in ACTIVE_STATUSES and order.rider_id is None:
                problems.append(f"Order #{order.id} is active but has no rider.")
            if order.status == STATUS_CREATED and order.rider_id is not None:
                problems.append(f"Order #{order.id} is pending but has rider #{order.rider_id}.")
        return problems

    # ----- persistence -----------------------------------------------------
    def save_state(self, path: str) -> None:
        """Persist funds, riders, orders, tick and configuration as JSON.

        Args:
            path: Destination file path.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_id_counter": globalvar.get_value("order_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", []) or []],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            logger.info("State saved to %s", path)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
