"""Order management: creation, assignment and rider selection."""

import logging
from typing import List, Optional

import globalvar
from order_model import Order, STATUS_PENDING
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive the order.

    Selection key (in order of priority):
        1. Fewest current (active) orders, so load is always balanced.
        2. Closest rider by Manhattan distance to the restaurant.
        3. Lowest rider ID as a deterministic tie-breaker.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen Rider, or None if no rider currently exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.restaurant

    def key(rider: Rider):
        """Sort key: (active order count, distance to restaurant, rider id)."""
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        return (len(rider.active_orders()), distance, rider.rider_id)

    return min(riders, key=key)


class OrderManager:
    """Owns the list of all orders and handles creation and assignment.

    Attributes:
        orders: All orders created during the session.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    def create_order(self, restaurant_pos, customer_pos) -> Order:
        """Create and store a new order.

        Args:
            restaurant_pos: [restaurant_x, restaurant_y].
            customer_pos: [customer_x, customer_y].

        Returns:
            The newly created Order (status "pending").
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        logger.info("Created order #%s", order.id)
        return order

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.accept_order(order)

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.orders if o.status == STATUS_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]

    def find_by_id(self, order_id: int) -> Optional[Order]:
        """Look up an order by its identifier."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
