"""System state management: funds, riders, ticks and recruitment.

:class:`SystemManager` owns the funds, the rider ID counter and the running
state. :func:`init_system` resets the global store and creates the manager.
"""

import logging
from typing import Any, Dict, List, Optional

from config import get_all_params, get_param
from globalvar import _init, current_tick, get_value, set_value
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, riders and the simulation lifecycle.

    Attributes:
        funds: System funds (integer, may become negative).
        running_state: True while the main loop should keep running.
        rider_id_counter: Last rider id issued (ids are auto-incremented).
    """

    def __init__(self, funds: int = 0) -> None:
        """Create the manager with a starting fund balance.

        Args:
            funds: Initial system funds.
        """
        self.funds = int(funds)
        self.running_state = True
        self.rider_id_counter = 0

    @property
    def riders(self) -> List[Rider]:
        """Return the global rider list (created if missing)."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def add_funds(self, amount: int) -> int:
        """Add (or subtract, for negative values) funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.
        """
        self.funds += int(amount)
        return self.funds

    def can_recruit(self) -> bool:
        """Return True when funds meet the recruitment threshold."""
        return self.funds >= int(get_param("recruit_threshold"))

    def create_rider(self) -> Rider:
        """Create a rider with the next unique id and register it.

        Returns:
            The newly created idle rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the threshold.

        The rider cost is deducted from the funds.

        Returns:
            The new rider, or None if funds are below the threshold.
        """
        if not self.can_recruit():
            return None
        self.funds -= int(get_param("rider_cost"))
        return self.create_rider()

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None.

        Args:
            rider_id: Rider identifier.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Rider identifier.

        Returns:
            True when the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        return True

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        self.running_state = False

    def advance_tick(self) -> Dict[str, Any]:
        """Advance the simulation by one tick.

        Every rider moves once, pending orders are retried, and recruitment
        is checked.

        Returns:
            Dictionary with keys "tick", "new_rider", "assigned" and "completed".
        """
        tick = current_tick() + 1
        set_value("tick", tick)
        completed_before = self._completed_count()
        for rider in list(self.riders):
            rider.move()
        completed = self._completed_count() - completed_before
        assigned = OrderManager().assign_pending()
        new_rider = self.check_recruitment()
        return {
            "tick": tick,
            "new_rider": new_rider,
            "assigned": assigned,
            "completed": completed,
        }

    @staticmethod
    def _completed_count() -> int:
        """Return the number of completed orders in the global store."""
        orders = get_value("orders") or []
        return sum(1 for order in orders if order.status == "completed")

    def check_consistency(self) -> List[str]:
        """Check internal consistency of riders and orders.

        Returns:
            A list of human-readable problem descriptions (empty when OK).
        """
        problems: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(
                    f"Rider {rider.rider_id} is {rider.state_name} with no orders"
                )
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"Order {order.id} is held by Rider {rider.rider_id} "
                        f"but records Rider {order.rider_id}"
                    )
                if order.status == "completed":
                    problems.append(
                        f"Completed Order {order.id} still held by Rider {rider.rider_id}"
                    )
        return problems

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system.

        Returns:
            Dictionary with parameters, funds, riders and order history.
        """
        return {
            "params": get_all_params(),
            "tick": current_tick(),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (get_value("orders") or [])],
        }


def init_system() -> SystemManager:
    """Initialise global state and create the system manager.

    Resets the global store, sets the rider list to empty, the tick to 0 and
    the funds to the configured starting balance. No rider is recruited yet;
    recruitment happens when funds reach the threshold.

    Returns:
        The initialised :class:`SystemManager`.
    """
    _init()
    system = SystemManager(funds=int(get_param("start_funds")))
    set_value("system", system)
    set_value("riders", [])
    set_value("orders", [])
    set_value("tick", 0)
    logger.info("System initialised with funds %s", system.funds)
    return system
