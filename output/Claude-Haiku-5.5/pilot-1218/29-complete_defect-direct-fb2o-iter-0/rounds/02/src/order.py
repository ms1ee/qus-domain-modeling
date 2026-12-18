"""Order management: creation, rider assignment and completion queries."""

import logging

import config
import globalvar
from order_model import (
    ORDER_CANCELLED,
    ORDER_COMPLETED,
    Order,
)
from rider import Rider  # noqa: F401  (used for type documentation)

logger = logging.getLogger(__name__)


def _manhattan(a, b):
    """Return the Manhattan distance between two coordinate pairs."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order):
    """Select the rider that should receive an order.

    Strategy: closest rider first. The score is the Manhattan distance from
    the rider to the restaurant plus a load penalty per already-assigned
    order, which balances load between riders. Ties are broken by rider id.

    Args:
        order (Order): The order to assign.

    Returns:
        Rider: The chosen rider, or None if no riders exist.
    """
    best = None
    best_key = None
    for rider in globalvar.get_list("riders"):
        distance = _manhattan(rider.position, order.res_pos)
        score = distance + config.LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders in the global order history."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and add it to the order history.

        Args:
            res_pos (sequence[int]): Restaurant ``(x, y)``.
            cus_pos (sequence[int]): Customer ``(x, y)``.

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos)
        order.start_tick = globalvar.get_value("tick", 0)
        globalvar.get_list("orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        The order is appended to ``rider.orders``; the rider performs the
        state transition on its next :meth:`Rider.move` call.

        Args:
            order (Order): Order to assign.

        Returns:
            Rider | None: The rider that received the order, or None when no
            rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        order.assigned_tick = globalvar.get_value("tick", 0)
        rider.orders.append(order)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order):
        """Cancel an order that could not be assigned and remove it from history.

        Args:
            order (Order): Order to cancel.
        """
        order.set_status(ORDER_CANCELLED)
        orders = globalvar.get_list("orders")
        if order in orders:
            orders.remove(order)

    def all_orders(self):
        """Return a copy of the full order history."""
        return list(globalvar.get_list("orders"))

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in globalvar.get_list("orders") if o.status != ORDER_COMPLETED]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in globalvar.get_list("orders") if o.status == ORDER_COMPLETED]
