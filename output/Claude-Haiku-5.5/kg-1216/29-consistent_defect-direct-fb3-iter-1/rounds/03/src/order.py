"""Order assignment: best-rider selection and the pending order queue."""

import logging
import math

from globalvar import get_value
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the rider that should receive ``order``.

    Strategy: distance-first. The rider with the smallest Euclidean distance
    to the restaurant is chosen. Ties are broken by the fewest active orders,
    then by the lowest rider ID.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = get_value("riders", []) or []
    best = None
    best_key = None
    rest_x, rest_y = order.restaurant
    for rider in riders:
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (distance, len(rider.active_orders()), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, keeps the pending queue and dispatches to riders.

    Attributes:
        system (SystemManager): Used for rider recruitment decisions.
        pending (list[Order]): Orders not yet assigned to a rider.
    """

    def __init__(self, system):
        """Create an order manager bound to ``system``.

        Args:
            system: SystemManager instance.
        """
        self.system = system
        self.pending = []

    def create_order(self, restaurant, customer):
        """Create an order, register it globally and queue it as pending.

        Args:
            restaurant: ``(x, y)`` restaurant coordinates.
            customer: ``(x, y)`` customer coordinates.

        Returns:
            The created Order.
        """
        order = Order(restaurant, customer)
        orders = get_value("orders")
        if orders is None:
            orders = []
            set_value_compat("orders", orders)
        orders.append(order)
        self.pending.append(order)
        logger.info("Order %s created: %s -> %s", order.id, order.restaurant, order.customer)
        return order

    def pending_count(self):
        """Return the number of orders waiting for a rider."""
        return len(self.pending)

    def dispatch(self):
        """Assign pending orders to riders, recruiting when required.

        Returns:
            List of dicts with keys ``order``, ``rider`` and ``recruited``.
        """
        assignments = []
        while self.pending:
            order = self.pending[0]
            new_rider = self.system.maybe_recruit(len(self.pending))
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning(
                    "No rider available for order %s; %d order(s) pending",
                    order.id,
                    len(self.pending),
                )
                break
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            self.pending.pop(0)
            assignments.append(
                {"order": order, "rider": rider, "recruited": new_rider is not None}
            )
            logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return assignments

    def submit(self, restaurant, customer):
        """Create a new order and immediately try to dispatch it.

        Args:
            restaurant: ``(x, y)`` restaurant coordinates.
            customer: ``(x, y)`` customer coordinates.

        Returns:
            Dict with keys ``order``, ``rider`` (None if still queued) and
            ``recruited`` (True if a rider was added for this order).
        """
        order = self.create_order(restaurant, customer)
        assignments = self.dispatch()
        for item in assignments:
            if item["order"] is order:
                return {
                    "order": order,
                    "rider": item["rider"],
                    "recruited": item["recruited"],
                }
        return {"order": order, "rider": None, "recruited": False}


def set_value_compat(key, value):
    """Store a global value (helper kept local to avoid a wide import)."""
    from globalvar import set_value

    set_value(key, value)
