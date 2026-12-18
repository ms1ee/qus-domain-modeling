"""System manager: funds, rider recruitment, simulation clock, and intake.

``globalvar`` is the single source of truth for system state (funds, riders,
rider ID counter, running flag and current tick). ``SystemManager`` exposes
them as properties so that any update made through ``globalvar`` is visible
to the manager and vice versa.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Sequence

import config
import globalvar
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns the simulation clock, riders, funds and the order manager.

    Attributes (backed by ``globalvar``):
        funds: Integer system funds; may be negative.
        riders: Dynamic list of riders.
        rider_id_counter: Last issued rider ID.
        running: Whether the main loop should keep running.
        current_tick: Simulated time in ticks.
        planner: Shared path planner.
        order_manager: Order creation and assignment component.
    """

    def __init__(self) -> None:
        """Create the system with configured starting values."""
        self.planner = PathPlanner()
        self.order_manager = OrderManager()
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])
        if globalvar.get_value("funds") is None:
            globalvar.set_value("funds", int(config.PARAMS["initial_funds"]))
        if globalvar.get_value("rider_id_counter") is None:
            globalvar.set_value("rider_id_counter", 0)
        if globalvar.get_value("running") is None:
            globalvar.set_value("running", True)
        if globalvar.get_value("current_tick") is None:
            globalvar.set_value("current_tick", 0)

    # ------------------------------------------------------------------
    # globalvar-backed state
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (stored in ``globalvar``)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Rider list (stored in ``globalvar``)."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @riders.setter
    def riders(self, value: List[Rider]) -> None:
        globalvar.set_value("riders", value)

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID (stored in ``globalvar``)."""
        return int(globalvar.get_value("rider_id_counter", 0) or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running(self) -> bool:
        """Main-loop running flag (stored in ``globalvar``)."""
        return bool(globalvar.get_value("running", True))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def current_tick(self) -> int:
        """Simulated time in ticks (stored in ``globalvar``)."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    # ------------------------------------------------------------------
    # Funds and recruitment
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> List[Rider]:
        """Add (or subtract, if negative) funds and recruit as needed.

        Args:
            amount: Integer amount to add.

        Returns:
            Riders recruited as a result of this change.
        """
        self.funds = self.funds + int(amount)
        return self.check_recruitment()

    def check_recruitment(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruited rider consumes ``rider_cost`` funds.

        Returns:
            Newly created riders.
        """
        threshold = int(config.PARAMS["recruit_threshold"])
        cost = max(1, int(config.PARAMS["rider_cost"]))
        new_riders: List[Rider] = []
        while self.funds >= threshold:
            self.funds = self.funds - cost
            new_riders.append(self.recruit_rider())
        return new_riders

    def recruit_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID."""
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id``, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no assigned orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def submit_order(self, coords: Sequence[int]) -> Dict[str, Any]:
        """Accept an order: collect its fee, recruit, and assign.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dictionary with keys ``order`` (Order), ``new_riders`` (list),
            and ``rider`` (assigned Rider or None if queued).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(coords, self.current_tick)
        new_riders = self.add_funds(config.PARAMS["order_fee"])
        self.order_manager.assign_pending()
        rider = (
            self.get_rider(order.rider_id)
            if order.rider_id is not None
            else None
        )
        return {"order": order, "new_riders": new_riders, "rider": rider}

    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Pending orders are assigned, every rider moves once, and orders
        delivered during this tick are returned.

        Returns:
            Orders completed during this tick.
        """
        self.current_tick = self.current_tick + 1
        self.order_manager.assign_pending()
        for rider in list(self.riders):
            rider.move()
        return self.order_manager.collect_completed()

    def run_until_complete(
        self, order: Order, max_ticks: Optional[int] = None
    ) -> bool:
        """Run ticks until ``order`` is completed or the limit is reached.

        Args:
            order: Order to wait for.
            max_ticks: Safety limit; defaults to ``max_ticks_per_order``.

        Returns:
            True if the order was completed.
        """
        limit = max_ticks or int(config.PARAMS["max_ticks_per_order"])
        for _ in range(limit):
            self.tick()
            if order.status == "completed":
                return True
        return False

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running = False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "parameters": dict(config.PARAMS),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str) -> bool:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        return True


def init_system() -> SystemManager:
    """Initialise global variables and create the system manager.

    Returns:
        The initialised ``SystemManager``.
    """
    globalvar._init()
    system = SystemManager()
    globalvar.set_value("system", system)
    logger.info("System initialised")
    return system
