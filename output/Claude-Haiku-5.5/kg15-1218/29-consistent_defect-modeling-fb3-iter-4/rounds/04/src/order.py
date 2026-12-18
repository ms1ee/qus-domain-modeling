"""Order assignment: best-rider selection and pending order dispatch."""

import logging
import math

import globalvar
from order_model import Order, STATUS_PENDING

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Choose the best rider for ``order``.

    Riders are ranked first by their number of current (active) orders, so the
    rider with the fewest orders is always preferred, and then by the Euclidean
    distance ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``
    from the rider to the restaurant.

    Args:
        order (Order): The order to assign.

    Returns:
        Rider | None: The selected rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt(
            (rider.x - order.restaurant_x) ** 2
            + (rider.y - order.restaurant_y) ** 2
        )
        key = (rider.assigned_count(), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Create, assign and track delivery orders.

    Attributes:
        orders (list[Order]): All orders created in this session.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new pending order.

        Args:
            res_pos: ``(x, y)`` of the restaurant (0-800).
            cus_pos: ``(x, y)`` of the customer (0-800).

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def pending_orders(self):
        """Return orders that have not been assigned to a rider yet."""
        return [o for o in self.orders if o.status == STATUS_PENDING]

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` by updating both objects.

        Args:
            order (Order): The order to assign.
            rider (Rider): The receiving rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)

    def dispatch_pending(self, system):
        """Assign every pending order, recruiting riders when needed.

        Recruitment rule: when the number of pending orders exceeds the number
        of idle riders and the system can afford a rider, a new rider is hired.

        Args:
            system (SystemManager): The owning system (provides riders/funds).

        Returns:
            list[tuple[Order, Rider]]: Pairs of newly assigned order and rider.
        """
        assigned = []
        for order in self.pending_orders():
            idle_count = len(system.idle_riders())
            pending_count = len(self.pending_orders())
            if pending_count > idle_count and system.can_recruit():
                system.recruit_rider()
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning("No rider available for order %s", order.id)
                continue
            self.assign(order, rider)
            assigned.append((order, rider))
        return assigned
