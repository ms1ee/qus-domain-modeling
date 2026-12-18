"""Order assignment: rider selection and the OrderManager."""

import logging

from globalvar import get_value, set_value
from order_model import Order

logger = logging.getLogger(__name__)

DEFAULT_MAX_ORDERS_PER_RIDER = 3


def find_best_rider_for_order(order):
    """Find the most suitable rider for an order.

    Selection is distance-first: the rider with the smallest Manhattan
    distance to the restaurant wins. Ties are broken by the smaller current
    load (load balancing) and then by the lower rider ID. Riders already at
    the per-rider order limit are skipped.

    Args:
        order: The order to assign (``order_model.Order``).

    Returns:
        The best ``Rider`` object, or None when no rider has spare capacity.
    """
    riders = get_value("riders") or []
    max_load = get_value("max_orders_per_rider") or DEFAULT_MAX_ORDERS_PER_RIDER
    rx, ry = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        key = (distance, load, rider.rider_id)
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
        """Assign an order to the best rider, recruiting one if necessary.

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
