"""Order lifecycle management and rider assignment.

Provides :class:`OrderManager` for pending, active and completed order
bookkeeping and :func:`find_best_rider_for_order` for the distance-first
assignment strategy.
"""

import logging
import math

import globalvar
from order_model import STATUS_COMPLETED

logger = logging.getLogger(__name__)


class OrderManager:
    """Track orders through pending, assigned and completed stages.

    Attributes:
        pending_orders (list[Order]): Orders waiting for a rider.
        active_orders (list[Order]): Orders assigned but not yet delivered.
        completed_orders (list[Order]): Delivered orders (history).
    """

    def __init__(self):
        """Create an empty order manager."""
        self.pending_orders = []
        self.active_orders = []
        self.completed_orders = []

    def submit(self, order):
        """Add a newly created order to the pending queue."""
        self.pending_orders.append(order)

    def mark_assigned(self, order):
        """Move an order from pending to active."""
        if order in self.pending_orders:
            self.pending_orders.remove(order)
        self.active_orders.append(order)

    def collect_completed(self):
        """Move delivered orders from active to completed.

        Returns:
            List of orders completed since the previous call.
        """
        finished = [o for o in self.active_orders if o.status == STATUS_COMPLETED]
        for order in finished:
            self.active_orders.remove(order)
            self.completed_orders.append(order)
        return finished

    def all_orders(self):
        """Return every order known to the system, in creation order."""
        orders = self.completed_orders + self.active_orders + self.pending_orders
        return sorted(orders, key=lambda o: o.id)


def find_best_rider_for_order(order):
    """Select the best rider for ``order`` using a distance-first strategy.

    The rider with the smallest Euclidean distance to the restaurant is
    chosen. Ties are broken by the fewest current orders, then by rider id.

    Args:
        order: The ``Order`` that needs a rider.

    Returns:
        The selected ``Rider``, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        logger.info("No riders available for order %d", order.id)
        return None

    rx, ry = order.restaurant_x, order.restaurant_y

    def ranking(rider):
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return (distance, rider.load, rider.rider_id)

    return min(riders, key=ranking)
