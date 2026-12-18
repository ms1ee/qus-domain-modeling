"""Order management: creation, distance-first rider assignment, and lifecycle queries."""

import logging
from typing import TYPE_CHECKING, List, Optional

import globalvar
from config import runtime_config
from grid import Point, manhattan
from order_model import Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the closest rider for an order, balancing load.

    The score is the Manhattan distance from the rider to the restaurant plus
    a penalty for each order the rider already holds. Ties are broken by the
    raw distance and then by rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The best ``Rider``, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    penalty = int(runtime_config("load_penalty", 200))
    best: Optional["Rider"] = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.restaurant_pos)
        key = (distance + penalty * len(rider.orders), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager and publish its list globally."""
        self.order_list: List[Order] = []
        globalvar.set_value("orders", self.order_list)

    def create_order(self, restaurant_pos: Point, customer_pos: Point) -> Order:
        """Create an order stamped with the current simulated time.

        Args:
            restaurant_pos: Restaurant ``(x, y)`` in 0-800.
            customer_pos: Customer ``(x, y)`` in 0-800.

        Returns:
            The newly created ``Order``.
        """
        order = Order(restaurant_pos, customer_pos)
        order.start_time = int(globalvar.get_value("simulated_time", 0) or 0)
        self.order_list.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order: Order) -> None:
        """Remove an order that could not be served.

        Args:
            order: Order to cancel.
        """
        if order in self.order_list:
            self.order_list.remove(order)
        order.status = "cancelled"

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given ID, or None.

        Args:
            order_id: Order identifier.
        """
        for order in self.order_list:
            if order.id == order_id:
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.order_list if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.order_list if o.status == "completed"]
