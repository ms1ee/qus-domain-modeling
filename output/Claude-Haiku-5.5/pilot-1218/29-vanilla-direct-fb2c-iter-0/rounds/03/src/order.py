"""Order assignment: best-rider selection and order lifecycle management."""

import logging
from typing import List, Optional, Tuple

import globalvar
from order_model import Order, euclidean

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3


def find_best_rider_for_order(order: Order):
    """Find the closest rider able to take ``order``.

    The distance is measured from the rider's current position to the
    restaurant: ``sqrt((rider_x - restaurant_x)**2 + (rider_y - restaurant_y)**2)``.
    Riders already holding ``MAX_ORDERS_PER_RIDER`` orders are skipped so
    that work is spread across riders. Ties go to the rider with fewer
    orders, then to the lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The best Rider, or None if no rider has spare capacity.
    """
    best = None
    best_key: Optional[Tuple[float, int, int]] = None
    rx, ry = order.res_pos
    for rider in globalvar.get_value("riders", []):
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        dist = euclidean(rider.x, rider.y, rx, ry)
        key = (dist, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Create, assign and track orders."""

    def all_orders(self) -> List[Order]:
        """Return the full order history."""
        return globalvar.get_value("orders", [])

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.all_orders() if o.status == Order.PENDING]

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if not o.is_completed]

    def get_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by its ID."""
        for order in self.all_orders():
            if order.id == order_id:
                return order
        return None

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from raw coordinates and store it in history.

        Args:
            res_pos: Raw restaurant ``(x, y)`` in 0-800.
            cus_pos: Raw customer ``(x, y)`` in 0-800.

        Returns:
            The new Order (status ``pending``).
        """
        order = Order(res_pos, cus_pos)
        self.all_orders().append(order)
        logger.info("order %s created", order.id)
        return order

    def assign_pending_orders(self) -> List[Tuple[Order, object]]:
        """Assign every pending order to its best available rider.

        Returns:
            List of ``(order, rider)`` pairs that were assigned.
        """
        assigned = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                continue
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            assigned.append((order, rider))
            logger.info("order %s assigned to rider %s",
                        order.id, rider.rider_id)
        return assigned
