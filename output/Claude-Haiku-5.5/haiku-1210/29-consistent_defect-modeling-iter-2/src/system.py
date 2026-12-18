"""Core system manager: funds, rider recruitment, dispatch and simulated time."""

import json
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_FUNDS_THRESHOLD = 300
RECRUIT_COST = 500


class SystemManager:
    """Manages system funds, the rider list, orders and the simulation clock.

    Attributes:
        order_manager: Handles order creation and dispatch.
        recruit_threshold: Minimum funds required to recruit a rider.
        recruit_cost: Funds deducted per recruited rider.
    """

    def __init__(self) -> None:
        """Create a system manager that uses the global variable store."""
        self.recruit_threshold: int = RECRUIT_FUNDS_THRESHOLD
        self.recruit_cost: int = RECRUIT_COST
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors backed by globalvar
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def current_time(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("current_time") or 0

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("is_running", False)

    def idle_rider_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for r in self.riders if r.state == STATE_IDLE)

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.funds = self.funds - self.recruit_cost
        logger.info("Recruited rider %s; funds now %s", counter, self.funds)
        return rider

    def maybe_recruit(self) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            Number of riders recruited by this check.
        """
        recruited = 0
        while (self.funds >= self.recruit_threshold
               and self.order_manager.pending_count() > self.idle_rider_count()):
            self.recruit_rider()
            recruited += 1
        return recruited

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]
                     ) -> Tuple[Order, Optional[Rider], int]:
        """Create an order, recruit if needed and dispatch it.

        Args:
            res_pos: Restaurant (x, y) coordinates.
            cus_pos: Customer (x, y) coordinates.

        Returns:
            Tuple (order, assigned_rider_or_None, number_of_riders_recruited).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self.maybe_recruit()
        rider = self.order_manager.dispatch(order)
        return order, rider, recruited

    def _dispatch_pending(self) -> None:
        """Try to dispatch every pending order (used on each tick)."""
        for order in self.order_manager.pending_orders():
            self.maybe_recruit()
            if self.order_manager.dispatch(order) is None:
                break

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> int:
        """Advance the simulation by one unit of time.

        Returns:
            The new current simulated time.
        """
        globalvar.set_value("current_time", self.current_time + 1)
        self._dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider %s failed to move; resetting state",
                                 rider.rider_id)
                rider.state = STATE_IDLE
        return self.current_time

    # ------------------------------------------------------------------
    # Persistence / configuration
    # ------------------------------------------------------------------
    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON configuration file.

        Recognized keys: initial_funds, recruit_threshold, recruit_cost.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.recruit_threshold = int(data.get("recruit_threshold",
                                              self.recruit_threshold))
        self.recruit_cost = int(data.get("recruit_cost", self.recruit_cost))
        if "initial_funds" in data:
            self.funds = int(data["initial_funds"])
        logger.info("Configuration loaded from %s", path)

    def save_state(self, path: str) -> None:
        """Persist parameters, riders and order history to a JSON file."""
        payload: Dict[str, Any] = {
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "recruit_threshold": self.recruit_threshold,
            "recruit_cost": self.recruit_cost,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system() -> SystemManager:
    """Initialize global variables and return a ready SystemManager.

    Sets funds to 1000, an empty rider list, rider ID counter 0,
    running state True and simulated time 0.

    Returns:
        A SystemManager bound to the freshly initialized global state.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_time", 0)
    globalvar.set_value("orders", [])
    return SystemManager()
