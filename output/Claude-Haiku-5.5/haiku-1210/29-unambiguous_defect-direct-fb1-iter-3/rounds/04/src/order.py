"""Order assignment: rider selection and the OrderManager."""

import logging

from globalvar import get_value, set_value
from order_model import Order
from rider import STATE_IDLE

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the nearest available rider for an order.

    A rider is available when it is idle (state 0) and holds no assigned
    orders. Selection is distance-first: the available rider with the
    smallest Manhattan distance to the restaurant wins. Ties are broken by
    the lower rider ID.

    Args:
        order: The order to assign (``order_model.Order``).

    Returns:
        The best ``Rider`` object, or None when no rider is available.
    """
    riders = get_value("riders") or []
    rx, ry = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        if rider.state != STATE_IDLE or rider.orders:
            continue
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        key = (distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        system: The ``SystemManager`` used to recruit riders when needed.
    """

    def __init__(self, system):
        """Create the manager.

        Args:
            system: A ``system.SystemManager`` instance.
        """
        self.system = system
        if get_value("orders") is None:
            set_value("orders", [])

    @staticmethod
    def _orders():
        """Return the global order history list."""
        return get_value("orders")

    def create_order(self, res_pos, cus_pos):
        """Create an order and store it in the order history.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Returns:
            The newly created ``Order``.
        """
        order = Order(res_pos, cus_pos, start_tick=get_value("tick") or 0)
        self._orders().append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the nearest available rider, recruiting if needed.

        Args:
            order: The order to assign.

        Returns:
            Tuple ``(rider, is_new_rider)``. ``rider`` is None when no rider
            is available and recruitment is not possible (the order is then
            marked pending).
        """
        rider = find_best_rider_for_order(order)
        is_new = False
        if rider is None:
            rider = self.system.recruit_rider()
            if rider is None:
                order.mark_pending()
                logger.warning("No rider available for order %s", order.id)
                return None, False
            is_new = True
        rider.assign_order(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, is_new

    def active_orders(self):
        """Return orders that are assigned or in transit."""
        return [o for o in self._orders()
                if o.status in (Order.STATUS_ASSIGNED, Order.STATUS_IN_TRANSIT)]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self._orders() if o.status == Order.STATUS_COMPLETED]
