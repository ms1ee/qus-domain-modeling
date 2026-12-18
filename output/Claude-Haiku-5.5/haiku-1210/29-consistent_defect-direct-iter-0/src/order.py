"""Order management: creation, rider assignment and retry of pending orders."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order
from rider import Rider
from system import SystemManager

logger = logging.getLogger("dispatch.order")

COORD_MIN = 0
COORD_MAX = 1000


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    The primary criterion is the Euclidean distance from the rider's current
    position to the restaurant, computed as
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    Ties are broken by the rider with the fewest current (active) orders.

    Args:
        order: The order to be assigned.

    Returns:
        The selected rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    rest_x, rest_y = order.res_pos
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        key = (distance, len(rider.active_orders()), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Handles order creation, dispatching and pending-order retries."""

    def __init__(self, system_manager: SystemManager) -> None:
        """Bind the manager to the system that owns funds and riders.

        Args:
            system_manager: The system used for rider recruitment.
        """
        self.system = system_manager

    @property
    def orders(self) -> List[Order]:
        """All orders created in this session (including completed ones)."""
        return globalvar.get_value("orders", [])

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [order for order in self.orders if order.status == "pending"]

    def create_order(self, restaurant: Tuple[int, int],
                     customer: Tuple[int, int]) -> Order:
        """Validate coordinates, create an order and register it.

        Args:
            restaurant: ``(x, y)`` restaurant input coordinates (0-1000).
            customer: ``(x, y)`` customer input coordinates (0-1000).

        Returns:
            The newly created order.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        for value in (*restaurant, *customer):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("coordinates must be integers")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}")
        order = Order(tuple(restaurant), tuple(customer))
        self.orders.append(order)
        logger.info("Order #%d created: restaurant %s customer %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def dispatch(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign ``order`` to the best rider, recruiting one if needed.

        Args:
            order: A pending order.

        Returns:
            Tuple of (assigned rider or None, whether a rider was recruited).

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != "pending":
            raise ValueError(f"Order #{order.id} is already {order.status}")
        recruited_rider = self.system.try_recruit(len(self.pending_orders()))
        recruited = recruited_rider is not None
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return None, recruited
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider, recruited

    def retry_pending(self) -> int:
        """Try to dispatch every pending order.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in self.pending_orders():
            rider, _ = self.dispatch(order)
            if rider is not None:
                assigned += 1
        return assigned

    def completed_orders(self) -> List[Order]:
        """Return all delivered orders."""
        return [order for order in self.orders if order.status == "completed"]
