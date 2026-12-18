"""System-level orchestration: funds, rider recruitment, orders and ticks."""

import logging
from typing import List, Optional, Tuple

import globalvar
from config import settings
from order import OrderManager
from order_model import DispatchError, Order, validate_coordinates
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for funds, the rider list, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create the manager; global state must already be initialized."""
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders (shared global list)."""
        return globalvar.get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @property
    def tick_count(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented unique ID.

        Returns:
            The new idle Rider, already added to the rider list.
        """
        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Rider #%d recruited", new_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> None:
        """Remove an idle rider that has no assigned orders.

        Args:
            rider_id: ID of the rider to remove.

        Raises:
            DispatchError: If the rider does not exist or still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise DispatchError(f"Rider #{rider_id} does not exist.")
        if rider.orders:
            raise DispatchError(f"Rider #{rider_id} has active orders and cannot be removed.")
        self.riders.remove(rider)
        logger.info("Rider #%d removed", rider_id)

    def try_recruit_rider(self) -> Optional[Rider]:
        """Recruit one rider when funds reach the recruit threshold.

        The recruit cost is deducted from funds so recruitment does not repeat
        indefinitely.

        Returns:
            The new Rider, or None when funds are below the threshold.
        """
        if self.funds < int(settings["recruit_threshold"]):
            return None
        globalvar.set_value("funds", self.funds - int(settings["recruit_cost"]))
        return self.create_rider()

    def start_order(self, coords: List[int]) -> Tuple[Order, Rider, bool]:
        """Create an order, recruit a rider if funds allow, and assign the order.

        Args:
            coords: Four integers ``[rx, ry, cx, cy]`` in the range 0-800.

        Returns:
            Tuple of (order, assigned rider, whether a new rider was recruited).

        Raises:
            DispatchError: If the input is invalid or no rider is available.
        """
        validated = validate_coordinates(coords)
        order = self.order_manager.create_order(validated)
        new_rider = self.try_recruit_rider()
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.order_manager.cancel_order(order)
            raise DispatchError(
                f"No rider available. Funds {self.funds} are below the recruit "
                f"threshold {settings['recruit_threshold']}."
            )
        return order, rider, new_rider is not None

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments the tick counter, moves every rider (passing the positions
        of the other riders as occupied cells to avoid collisions), and checks
        the recruitment trigger.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        riders = list(self.riders)
        for rider in riders:
            occupied = {other.position for other in riders if other is not rider}
            rider.move(occupied)
        self.try_recruit_rider()


def init_system() -> SystemManager:
    """Initialize global state and return a ready SystemManager.

    Returns:
        A SystemManager with an empty rider list, counter 0, running True and
        tick 0.
    """
    globalvar._init()
    logger.info("System initialized with funds %s", settings["initial_funds"])
    return SystemManager()
