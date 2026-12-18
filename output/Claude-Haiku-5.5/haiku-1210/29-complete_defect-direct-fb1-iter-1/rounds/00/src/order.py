"""Order management: creation, rider assignment and pending queue."""

import logging

import config as config_module
import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def _current_config():
    """Return the active configuration, falling back to defaults."""
    return globalvar.get_value("config") or config_module.DEFAULT_CONFIG


def find_best_rider_for_order(order):
    """Choose the best rider for ``order``.

    The score is the Manhattan distance from the rider to the restaurant
    access point plus a load penalty for each order the rider already has.
    The lowest score wins (closest-rider-first with load balancing), and
    ties are broken by the lower rider ID.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    penalty = _current_config()["load_penalty"]
    best = None
    best_key = None
    for rider in riders:
        distance = (abs(rider.x - order.res_access[0])
                    + abs(rider.y - order.res_access[1]))
        key = (distance + penalty * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Owns all orders and the queue of orders waiting for a rider.

    Attributes:
        orders: Every order created in this session (history included).
        pending: Orders that have not yet been assigned to a rider.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create an order and place it in the pending queue.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            The new ``Order``.

        Raises:
            grid.CoordinateError: If a coordinate is invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %s created", order.id)
        return order

    def assign(self, order):
        """Try to assign ``order`` to the best available rider.

        Returns:
            The assigned ``Rider``, or None if the order stays pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id,
                    rider.rider_id)
        return rider

    def assign_pending(self):
        """Assign every pending order that can currently be served.

        Returns:
            A list of ``(order, rider)`` tuples for newly assigned orders.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.assign(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def completed_orders(self):
        """Return the list of completed orders."""
        return [order for order in self.orders if order.status == "completed"]

    def find_order(self, order_id):
        """Return the order with ``order_id``, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def to_list(self):
        """Return all orders as JSON-serialisable dictionaries."""
        return [order.to_dict() for order in self.orders]
