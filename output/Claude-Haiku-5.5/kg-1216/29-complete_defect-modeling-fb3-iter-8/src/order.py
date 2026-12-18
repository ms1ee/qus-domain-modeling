"""Order assignment: rider selection and the order manager."""

import logging
from typing import List, Optional

import globalvar
from order_model import Order
from rider import Rider
from grid import manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best idle rider for an order.

    The strategy is distance-first: the closest idle rider to the restaurant
    wins. Ties are broken for load balancing by preferring the rider with
    fewer completed deliveries, then fewer current orders, then the lower ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen ``Rider``, or None if no rider is currently idle.
    """
    riders = globalvar.get_value("riders") or []
    candidates = [r for r in riders if r.is_idle()]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda r: (
            manhattan(r.position, order.restaurant),
            r.completed_count,
            len(r.orders),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self):
        """Attach to the global order list and create an empty pending queue."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        self.orders: List[Order] = orders
        self.pending: List[Order] = []

    def create_order(self, restaurant_xy, customer_xy) -> Order:
        """Create a new order and store it.

        Args:
            restaurant_xy: Restaurant coordinates ``(x, y)``.
            customer_xy: Customer coordinates ``(x, y)``.

        Returns:
            The created ``Order``.
        """
        order = Order(restaurant_xy, customer_xy)
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none is idle.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.activate_pending_order()
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def enqueue(self, order: Order) -> None:
        """Place an unassigned order in the pending queue."""
        if order not in self.pending:
            self.pending.append(order)

    def dispatch_pending(self) -> List[Rider]:
        """Try to assign every pending order to an idle rider.

        Returns:
            List of riders that received an order during this call.
        """
        assigned: List[Rider] = []
        for order in list(self.pending):
            rider = self.assign(order)
            if rider is not None:
                self.pending.remove(order)
                assigned.append(rider)
        return assigned

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in self.orders if not o.is_completed]
