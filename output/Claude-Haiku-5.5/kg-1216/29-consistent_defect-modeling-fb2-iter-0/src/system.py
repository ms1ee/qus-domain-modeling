"""System manager for the food delivery dispatch simulator.

SystemManager owns the funds, the rider list, the rider ID counter, the
running flag and the simulated clock. Those values live in the globalvar
module so that all modules see the same state.
"""

import json
import logging
from typing import Any, Dict, List, Tuple

import globalvar
from globalvar import get_value, set_value
from order import OrderManager
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500
VALID_STATES = (0, 1, 2)


def init_system() -> "SystemManager":
    """Initialize global state and return a SystemManager.

    Resets global variables to their defaults (funds 1000, empty rider list,
    rider ID counter 0, running True, simulated time 0).

    Returns:
        A SystemManager bound to the freshly initialized global state.
    """
    globalvar._init()
    logger.info("System initialized.")
    return SystemManager()


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    # ----- global state accessors -------------------------------------------------
    @property
    def funds(self) -> int:
        """System funds (may be negative)."""
        return int(get_value("funds"))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID issued."""
        return int(get_value("rider_id_counter"))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running"))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        set_value("is_running", bool(value))

    @property
    def simulated_time(self) -> int:
        """Number of ticks elapsed."""
        return int(get_value("simulated_time"))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return get_value("riders")

    @property
    def pending_orders(self) -> List[Order]:
        """Orders waiting for assignment."""
        return get_value("pending_orders")

    # ----- rider management -------------------------------------------------------
    def idle_rider_count(self) -> int:
        """Number of riders without active orders."""
        return sum(1 for rider in self.riders if rider.is_free())

    def can_recruit(self) -> bool:
        """True when funds are sufficient for recruitment."""
        return self.funds >= RECRUIT_MIN_FUNDS

    def recruit_rider(self) -> Rider:
        """Create a new rider, charging the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds = self.funds - RECRUIT_COST
        logger.info("Recruited rider %d; funds now %d", rider.rider_id, self.funds)
        return rider

    def ensure_capacity(self) -> List[Rider]:
        """Recruit riders while pending orders exceed idle riders and funds allow.

        Returns:
            List of riders created by this call.
        """
        created: List[Rider] = []
        while len(self.pending_orders) > self.idle_rider_count() and self.can_recruit():
            created.append(self.recruit_rider())
        return created

    # ----- orders -----------------------------------------------------------------
    def dispatch_pending(self) -> List[Order]:
        """Assign every pending order to the best rider, if any rider exists.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self.pending_orders):
            if not self.riders:
                break
            self.order_manager.assign_order(order)
            self.pending_orders.remove(order)
            assigned.append(order)
        return assigned

    def submit_order(self, restaurant_pos, customer_pos) -> Tuple[Order, List[Rider]]:
        """Create an order, recruit riders if needed, and assign it.

        Args:
            restaurant_pos: Restaurant (x, y).
            customer_pos: Customer (x, y).

        Returns:
            Tuple (order, riders_created_for_this_order).
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        self.pending_orders.append(order)
        created = self.ensure_capacity()
        self.dispatch_pending()
        return order, created

    # ----- simulation -------------------------------------------------------------
    def tick(self) -> List[str]:
        """Advance the simulation by one tick.

        Order of operations: advance the clock, recruit/assign pending orders,
        move every rider, then run consistency checks.

        Returns:
            List of consistency warnings found after the tick (empty if none).
        """
        if not self.is_running:
            return []
        set_value("simulated_time", self.simulated_time + 1)
        self.ensure_capacity()
        self.dispatch_pending()
        for rider in self.riders:
            rider.move()
        return self.check_consistency()

    def stop(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    def check_consistency(self) -> List[str]:
        """Verify and repair basic system state invariants.

        Returns:
            Human-readable descriptions of issues found (and repaired).
        """
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected.")
        for rider in self.riders:
            if rider.state not in VALID_STATES:
                issues.append(f"Rider {rider.rider_id} had invalid state {rider.state}; reset to idle.")
                rider.state = IDLE
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order {order.id} listed under rider {rider.rider_id} but assigned to {order.rider_id}."
                    )
        if not isinstance(self.funds, int):
            issues.append("Funds were not an integer; repaired.")
            self.funds = int(self.funds)
        for issue in issues:
            logger.warning(issue)
        return issues

    # ----- persistence ------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Save funds, time, riders and orders to a JSON file.

        Args:
            path: Destination file path.
        """
        data: Dict[str, Any] = {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "orders": [order.id for order in rider.orders],
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in self.order_manager.orders],
            "pending_orders": [order.id for order in self.pending_orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def load_config(path: str) -> Dict[str, Any]:
    """Load a JSON configuration file and apply supported parameters.

    Supported keys: "funds" (int).

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The parsed configuration dictionary.

    Raises:
        OSError, ValueError: If the file cannot be read or parsed.
    """
    with open(path, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    if not isinstance(config, dict):
        raise ValueError("Configuration root must be a JSON object.")
    if "funds" in config:
        set_value("funds", int(config["funds"]))
    return config
