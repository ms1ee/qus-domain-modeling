"""System initialization and the core SystemManager.

SystemManager owns funds, rider creation (recruitment), the simulation clock
and the main tick procedure. Its state lives in the globalvar store.
"""

import json
import logging
import os
from typing import Any, Dict, List, Tuple

import settings
from globalvar import _init, get_value, set_value
from order import OrderManager
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from rider import STATE_IDLE, Rider
from settings import get_param

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialize the global variables used by the simulator.

    Sets the rider list, rider id counter, running state, funds (from the
    ``initial_funds`` parameter), simulated time and order lists.
    """
    _init()
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running_state", True)
    set_value("funds", int(get_param("initial_funds")))
    set_value("current_tick", 0)
    set_value("orders", [])
    set_value("pending_orders", [])
    logger.info("System initialized.")


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create the manager; call :func:`init_system` before use."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------ properties
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider identifier issued."""
        return int(get_value("rider_id_counter", 0))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(get_value("running_state", False))

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(get_value("current_tick", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return get_value("riders", [])

    # ------------------------------------------------------------ riders
    def create_rider(self) -> Rider:
        """Create a new idle rider with the next unique identifier.

        Returns:
            The created rider.
        """
        counter = self.rider_id_counter + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %d recruited", counter)
        return rider

    def get_rider(self, rider_id: int) -> Rider:
        """Return the rider with ``rider_id``.

        Raises:
            KeyError: If no such rider exists.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        raise KeyError(f"rider {rider_id} not found")

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Returns:
            True if the rider was removed, False if not found or busy.
        """
        for rider in list(self.riders):
            if rider.rider_id == rider_id:
                if rider.orders:
                    logger.warning("Rider %d is busy and cannot be removed", rider_id)
                    return False
                self.riders.remove(rider)
                return True
        return False

    def check_recruitment(self) -> bool:
        """Recruit a rider when funds reach the recruit threshold.

        The recruit cost is deducted from the funds.

        Returns:
            True if a rider was recruited.
        """
        if self.funds >= get_param("recruit_threshold"):
            self.funds = self.funds - get_param("recruit_cost")
            self.create_rider()
            return True
        return False

    # ------------------------------------------------------------ orders
    def place_order(self, res_pos: Tuple[int, int],
                    cus_pos: Tuple[int, int]) -> Tuple[Order, bool]:
        """Create an order, recruit if affordable and try to assign it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Tuple ``(order, new_rider_added)``.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        added = self.check_recruitment()
        self.order_manager.assign_pending()
        return order, added

    # ------------------------------------------------------------ simulation
    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Steps: advance the clock, recruit if possible, assign pending orders,
        move every rider, collect completed deliveries, and check state
        consistency. A failing rider is isolated and logged so that the rest
        of the system keeps running.

        Returns:
            Orders completed during this tick.
        """
        set_value("current_tick", self.current_tick + 1)
        self.check_recruitment()
        self.order_manager.assign_pending()

        completed: List[Order] = []
        for rider in list(self.riders):
            try:
                done = rider.move()
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider %d failed during tick; resetting motion", rider.rider_id)
                rider.special_case = False
                continue
            if done is not None:
                completed.append(done)

        for issue in self.check_consistency():
            logger.warning("Consistency issue: %s", issue)
        return completed

    def check_consistency(self) -> List[str]:
        """Check the internal state for inconsistencies.

        Returns:
            A list of human-readable issue descriptions (empty if healthy).
        """
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider identifiers")
        for rider in self.riders:
            if rider.state == STATE_IDLE and rider.orders:
                if any(o.status != "assigned" for o in rider.orders):
                    issues.append(f"rider {rider.rider_id} idle with active orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} owner mismatch")
                if order.status == STATUS_COMPLETED:
                    issues.append(f"completed order {order.id} still assigned")
        for order in get_value("pending_orders", []):
            if order.status != STATUS_PENDING:
                issues.append(f"pending order {order.id} has status {order.status}")
        return issues

    def stop(self) -> None:
        """Request the main loop to terminate."""
        set_value("running_state", False)

    # ------------------------------------------------------------ persistence
    def save_state(self, path: str) -> None:
        """Save configuration, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "config": dict(settings.PARAMS),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in get_value("orders", [])],
        }
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
