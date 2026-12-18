"""System-level state: funds, rider recruitment and the simulation clock."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import CONFIG
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, riders, orders and the simulated time.

    Attributes:
        funds: System fund balance (integer, may be negative).
        rider_id_counter: Last issued rider identifier.
        running_state: Whether the main loop should keep running.
        current_tick: Number of simulated ticks elapsed.
        order_manager: The :class:`OrderManager` instance.
    """

    def __init__(self) -> None:
        """Create the manager with configured initial funds."""
        self.funds = int(CONFIG["initial_funds"])
        self.rider_id_counter = 0
        self.running_state = True
        self.current_tick = 0
        self.order_manager = OrderManager()

    @property
    def riders(self) -> List[Rider]:
        """The rider list stored in the global variable store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented id and add it to the list.

        Returns:
            The newly created :class:`Rider`.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while funds meet the hiring threshold.

        Each hire costs ``rider_hiring_cost`` funds.

        Returns:
            The list of riders recruited by this call.
        """
        threshold = int(CONFIG["rider_hiring_threshold"])
        cost = int(CONFIG["rider_hiring_cost"])
        new_riders: List[Rider] = []
        while self.funds >= threshold:
            self.funds -= cost
            new_riders.append(self.create_rider())
        return new_riders

    def submit_order(self, restaurant: Any, customer: Any) -> Dict[str, Any]:
        """Accept a new order from the user.

        Credits the order fee, recruits riders if funds allow, and dispatches
        the order.

        Args:
            restaurant: ``(x, y)`` of the restaurant.
            customer: ``(x, y)`` of the customer.

        Returns:
            Dictionary with keys ``order``, ``new_riders`` and ``rider``
            (the assigned rider, or None if the order is pending).
        """
        self.funds += int(CONFIG["order_fee"])
        order = self.order_manager.create_order(restaurant, customer)
        new_riders = self.recruit_if_needed()
        self.order_manager.dispatch(order)
        self.order_manager.dispatch_pending()
        rider = self._rider_by_id(order.rider_id)
        return {"order": order, "new_riders": new_riders, "rider": rider}

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Dispatches pending orders, then moves every rider. A failing rider is
        repaired so that one error does not stop the whole simulation.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        self.order_manager.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery is intentional
                logger.exception("Error moving rider %d", rider.rider_id)
                rider.repair()

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def _rider_by_id(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        if rider_id is None:
            return None
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None


def init_system() -> SystemManager:
    """Initialise global variables and create the system manager.

    Sets the rider list to empty, the tick counter to 0 and the running state
    to True, then creates a :class:`SystemManager`.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("running_state", True)
    manager = SystemManager()
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
