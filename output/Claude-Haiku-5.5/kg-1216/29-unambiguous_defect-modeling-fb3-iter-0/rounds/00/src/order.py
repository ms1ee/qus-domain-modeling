"""Order creation, distance-first rider assignment, and dispatch."""

import logging

import globalvar
from config import get_setting
from grid import manhattan
from order_model import STATUS_PENDING, Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider's position to the
    restaurant plus a load penalty per already-assigned order. Riders at
    their order capacity are skipped. Ties keep the earliest rider in the
    list.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen :class:`rider.Rider`, or ``None`` if no rider has spare
        capacity.
    """
    riders = globalvar.get_value("riders") or []
    max_orders = int(get_setting("max_orders_per_rider"))
    penalty = int(get_setting("load_penalty"))
    best = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        score = manhattan((rider.x, rider.y), order.res_pos) + penalty * len(rider.orders)
        if best_score is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, dispatches and tracks orders in the global order history."""

    def __init__(self):
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self):
        """Return the list of all orders created so far."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos, cus_pos):
        """Create an order and record it in the history.

        Args:
            res_pos: Restaurant ``(x, y)`` in map units.
            cus_pos: Customer ``(x, y)`` in map units.

        Returns:
            The new :class:`order_model.Order`.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %d created: restaurant=%s customer=%s", order.id, order.res_pos, order.cus_pos)
        return order

    def dispatch(self, order):
        """Assign a pending order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or ``None`` if none was
            available.
        """
        if order.status != STATUS_PENDING:
            return None
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider
