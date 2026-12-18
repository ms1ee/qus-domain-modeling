"""Order management: nearest-rider assignment and order bookkeeping."""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the rider closest to the order's restaurant.

    Distance is Euclidean: sqrt((rider_x - restaurant_x)^2 +
    (rider_y - restaurant_y)^2). Ties are broken by the smaller number of
    assigned orders (load balancing), then by rider id.

    Args:
        order: Order whose restaurant position is the reference point.

    Returns:
        Rider: The best candidate, or None if there are no riders.
    """
    riders = globalvar.get_value("riders") or []
    rx, ry = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders (list[Order]): All orders created in this session.
    """

    def __init__(self):
        """Create an empty order manager and publish its order list."""
        self.orders = []
        globalvar.set_value("orders", self.orders)

    def create_order(self, rest_x, rest_y, cust_x, cust_y):
        """Create and register a new order from raw coordinates.

        Args:
            rest_x, rest_y: Restaurant coordinates (0-800).
            cust_x, cust_y: Customer coordinates (0-800).

        Returns:
            Order: The newly created order (status "pending").
        """
        order = Order((rest_x, rest_y), (cust_x, cust_y))
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def pending_orders(self):
        """Return orders that have not been assigned yet."""
        return [o for o in self.orders if o.status == "pending"]

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]

    def assign_order(self, order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Target Rider.

        Returns:
            bool: True when the assignment succeeded.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return True

    def dispatch(self, order):
        """Pick the best rider for ``order`` and assign it.

        Args:
            order: Pending order to dispatch.

        Returns:
            Rider | None: The rider that received the order, or None if no
            rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        self.assign_order(order, rider)
        return rider
