"""Order assignment logic and the order registry."""

import logging

from globalvar import get_value
from order_model import Order, manhattan, validate_coordinates, STATUS_COMPLETED

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order using a distance-first rule.

    The rider with the smallest Manhattan distance from its current position
    to the restaurant is chosen. When two riders are equally close, the one
    carrying fewer orders wins (load balancing), and then the lower rider ID.
    Riders already at ``MAX_ORDERS_PER_RIDER`` are excluded.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or None if no rider can take the order.
    """
    riders = get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        key = (distance, load, rider.rider_id)
        if best is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders (list[Order]): Every order that has been created and dispatched.
    """

    def __init__(self):
        """Create an empty order registry."""
        self.orders = []

    def create_order(self, values) -> Order:
        """Validate user coordinates and create an order.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A new, unassigned ``Order``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        coords = validate_coordinates(values)
        order = Order(coords[:2], coords[2:])
        logger.info("Created order %s", order.id)
        return order

    def dispatch(self, order):
        """Assign an order to the best rider, recruiting one if needed.

        A new rider is recruited when no rider is currently idle and the
        system has enough funds. The order is then given to the best rider
        by appending it to ``rider.orders``.

        Args:
            order: The order to dispatch.

        Returns:
            Tuple ``(rider, is_new_rider)``. ``rider`` is None when no rider
            could accept the order.
        """
        system = get_value("system")
        riders = get_value("riders") or []
        is_new = False
        if system is not None and not any(r.is_idle for r in riders):
            if system.recruit_rider() is not None:
                is_new = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None, False
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        self.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, is_new

    def active_orders(self) -> list:
        """Return orders that have not been completed yet."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self) -> list:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]
