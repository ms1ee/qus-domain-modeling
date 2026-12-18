"""Order management: creation, dispatch and rider assignment."""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from order_model import Order, validate_coordinates
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    The rider with the fewest active orders is preferred. Ties are broken
    by the Euclidean distance between the rider and the restaurant:
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The order to be assigned.

    Returns:
        The chosen rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider: Rider):
        load = len(rider.active_orders())
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        return (load, distance, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, dispatches them to riders and tracks pending work."""

    def __init__(self, system: SystemManager) -> None:
        """Create an order manager bound to a system manager.

        Args:
            system: The SystemManager that owns funds and riders.
        """
        self.system = system
        self.pending: List[Order] = []

    def create_order(self, coords: Sequence[int]) -> Order:
        """Validate coordinates and create a pending order.

        Args:
            coords: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            The newly created order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        res_x, res_y, cus_x, cus_y = validate_coordinates(coords)
        order = Order((res_x, res_y), (cus_x, cus_y))
        globalvar.get_value("orders").append(order)
        self.pending.append(order)
        logger.info("Created order %d", order.id)
        return order

    def rider_for(self, order: Order) -> Optional[Rider]:
        """Return the rider currently assigned to ``order``, if any."""
        if order.rider_id is None:
            return None
        for rider in globalvar.get_value("riders", []):
            if rider.rider_id == order.rider_id:
                return rider
        return None

    def process_pending(self) -> bool:
        """Recruit riders if needed and assign pending orders.

        Returns:
            True if at least one new rider was recruited.
        """
        new_rider = False
        while self.pending and self.system.should_recruit(len(self.pending)):
            self.system.recruit_rider()
            new_rider = True

        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            rider.sync_state()
            self.pending.remove(order)
        return new_rider

    def submit(self, coords: Sequence[int]) -> Dict[str, Any]:
        """Create an order and dispatch it immediately if possible.

        Args:
            coords: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            Dictionary with keys "order", "rider" (Rider or None) and
            "new_rider" (bool).
        """
        order = self.create_order(coords)
        new_rider = self.process_pending()
        return {
            "order": order,
            "rider": self.rider_for(order),
            "new_rider": new_rider,
        }
