"""Order management: creation, rider selection and dispatching."""

import logging
import math
from typing import List, Optional, Tuple

from globalvar import get_value
from order_model import MAP_SIZE, ORDER_PENDING, Order
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    Riders are ranked by the number of their current (unfinished) orders
    first, so the rider with the fewest orders is always preferred. Ties are
    broken by the Euclidean distance from the rider to the restaurant:
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None if no rider exists.
    """
    riders = get_value("riders", []) or []
    if not riders:
        return None
    rest_x, rest_y = order.res_pos

    def rank(rider: Rider) -> Tuple[int, float, int]:
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        return rider.active_order_count, distance, rider.rider_id

    return min(riders, key=rank)


class OrderManager:
    """Creates orders, keeps the pending queue and dispatches to riders."""

    def __init__(self, system: SystemManager) -> None:
        """Create an order manager bound to a system manager.

        Args:
            system: The SystemManager handling funds and recruitment.
        """
        self.system = system
        self.pending: List[Order] = []

    def create_order(
        self,
        restaurant_x: int,
        restaurant_y: int,
        customer_x: int,
        customer_y: int,
    ) -> Order:
        """Create a new order from four integer coordinates.

        Args:
            restaurant_x: Restaurant x coordinate (0-MAP_SIZE range enforced).
            restaurant_y: Restaurant y coordinate.
            customer_x: Customer x coordinate.
            customer_y: Customer y coordinate.

        Returns:
            The created Order, which is added to the pending queue.

        Raises:
            ValueError: If any coordinate is not an integer or out of range.
        """
        values = [restaurant_x, restaurant_y, customer_x, customer_y]
        for value in values:
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("Coordinates must be integers.")
            if value < 0 or value > 1000:
                raise ValueError(f"Coordinate {value} is out of range 0-1000.")
        order = Order((restaurant_x, restaurant_y), (customer_x, customer_y))
        get_value("orders").append(order)
        self.pending.append(order)
        logger.info("Created order %s: res=%s cus=%s", order.id, order.res_pos, order.cus_pos)
        return order

    def dispatch(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign ``order`` to the best rider, recruiting one if needed.

        Args:
            order: A pending order.

        Returns:
            A tuple ``(rider, recruited)``. ``rider`` is None when no rider
            could be found or recruited; ``recruited`` is True when a new rider
            was created during this call.
        """
        if order.status != ORDER_PENDING or order not in self.pending:
            return None, False

        recruited = False
        if self.system.should_recruit(len(self.pending)):
            self.system.recruit_rider()
            recruited = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, recruited

        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        self.pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, recruited

    def dispatch_pending(self) -> List[Tuple[Order, Rider]]:
        """Try to assign every pending order.

        Returns:
            A list of ``(order, rider)`` pairs assigned during this call.
        """
        assigned: List[Tuple[Order, Rider]] = []
        for order in list(self.pending):
            rider, _ = self.dispatch(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    @staticmethod
    def map_limit() -> int:
        """Return the maximum map coordinate in units."""
        return MAP_SIZE
