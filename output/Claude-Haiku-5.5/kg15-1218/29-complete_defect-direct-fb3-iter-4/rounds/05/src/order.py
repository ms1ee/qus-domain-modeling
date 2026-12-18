"""Order creation, intelligent assignment and dispatch bookkeeping."""

import logging

import globalvar
from grid import validate_coordinate, manhattan
from order_model import Order, STATUS_PENDING

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200
ORDER_FIELD_NAMES = ("restaurant x", "restaurant y",
                     "customer x", "customer y")


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    The score of each rider is the Manhattan distance from its current
    position to the restaurant plus a load penalty per queued order. This
    gives the closest-rider-first strategy while spreading work across
    riders (competitive, load-balanced assignment). Ties are broken by the
    lower rider ID.

    Args:
        order: The :class:`order_model.Order` to dispatch.

    Returns:
        The selected :class:`rider.Rider`, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best_rider = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best_rider = rider
    return best_rider


class OrderManager:
    """Creates, dispatches and tracks orders.

    Orders that cannot be dispatched (no riders available) are kept in the
    pending queue and retried on every tick.
    """

    def __init__(self):
        """Ensure the order and pending-order lists exist in global state."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])
        if globalvar.get_value("pending_orders") is None:
            globalvar.set_value("pending_orders", [])

    def all_orders(self):
        """Return a copy of the full order history."""
        return list(globalvar.get_value("orders", []))

    def pending_orders(self):
        """Return a copy of the list of orders waiting for a rider."""
        return list(globalvar.get_value("pending_orders", []))

    def create_order(self, coords):
        """Create and register an order from four raw coordinates.

        Args:
            coords: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` of integers in the range 0-800.

        Returns:
            The newly created :class:`order_model.Order`.

        Raises:
            ValueError: If the sequence length is wrong or a value is out of
                range.
            TypeError: If a value is not an integer.
        """
        if not isinstance(coords, (list, tuple)) or len(coords) != 4:
            raise ValueError("an order needs exactly four coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y")
        values = [validate_coordinate(value, name)
                  for value, name in zip(coords, ORDER_FIELD_NAMES)]
        order = Order((values[0], values[1]), (values[2], values[3]))
        globalvar.get_value("orders").append(order)
        logger.info("order #%s created", order.id)
        return order

    def dispatch(self, order):
        """Assign ``order`` to the best rider, or queue it as pending.

        Args:
            order: The order to dispatch.

        Returns:
            The assigned :class:`rider.Rider`, or None if the order was
            queued because no rider is available.
        """
        rider = self._try_assign(order)
        if rider is None:
            order.status = STATUS_PENDING
            pending = globalvar.get_value("pending_orders")
            if order not in pending:
                pending.append(order)
            logger.info("order #%s queued: no rider available", order.id)
        return rider

    def dispatch_pending(self):
        """Retry assignment for all pending orders.

        Returns:
            The number of orders that were assigned during this call.
        """
        pending = globalvar.get_value("pending_orders")
        if not pending:
            return 0
        remaining = []
        assigned = 0
        for order in list(pending):
            if self._try_assign(order) is None:
                remaining.append(order)
            else:
                assigned += 1
        pending[:] = remaining
        return assigned

    def _try_assign(self, order):
        """Find a rider for ``order`` and append the order to its queue.

        Args:
            order: The order to assign.

        Returns:
            The assigned rider, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order #%s assigned to rider #%s",
                    order.id, rider.rider_id)
        return rider
