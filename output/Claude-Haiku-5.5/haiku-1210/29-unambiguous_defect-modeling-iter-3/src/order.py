"""Order assignment and order lifecycle management."""

import logging

from globalvar import get_value, set_value
from order_model import STATUS_COMPLETED, Order, manhattan

logger = logging.getLogger("dispatch.order")

LOAD_PENALTY = 100          # Distance-equivalent penalty per already-assigned order.
DEFAULT_MAX_ORDERS = 3
DEFAULT_MAX_COMPLETED = 500


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order (distance-first with load
    balancing). Riders already holding the maximum number of orders are
    skipped.

    Args:
        order: The :class:`order_model.Order` to be assigned.

    Returns:
        The best :class:`rider.Rider`, or None if no rider can accept it.
    """
    riders = get_value("riders", []) or []
    max_orders = get_value("max_orders_per_rider", DEFAULT_MAX_ORDERS)
    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = manhattan((rider.x, rider.y), order.restaurant)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, tracks and prunes orders.

    All orders are kept in the global variable ``"orders"``.
    """

    def __init__(self):
        """Ensure the global order list exists."""
        if get_value("orders") is None:
            set_value("orders", [])

    @property
    def orders(self):
        """Return the list of all tracked orders."""
        return get_value("orders")

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            The newly created :class:`order_model.Order`.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.prune()
        logger.info("Created order %s", order.id)
        return order

    def remove_order(self, order):
        """Remove an order from tracking (used when dispatch fails)."""
        if order in self.orders:
            self.orders.remove(order)

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self):
        """Return completed orders."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def find(self, order_id):
        """Return the order with ``order_id``, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def prune(self):
        """Drop the oldest completed orders beyond the configured history size."""
        limit = get_value("max_completed_orders", DEFAULT_MAX_COMPLETED)
        completed = self.completed_orders()
        excess = len(completed) - limit
        if excess > 0:
            to_remove = set(id(o) for o in completed[:excess])
            self.orders[:] = [o for o in self.orders if id(o) not in to_remove]
