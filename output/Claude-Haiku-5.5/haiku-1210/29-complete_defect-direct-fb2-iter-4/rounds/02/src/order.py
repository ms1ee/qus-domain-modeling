"""Order assignment and management.

Assignment strategy: closest rider first, with a load penalty per active
order so that work is balanced across riders.
"""

import logging

import config
import globalvar
from order_model import Order

LOGGER = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Return the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant
    plus ``load_penalty`` for every order the rider already carries. The
    lowest score wins; ties go to the lower rider ID.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    penalty = config.get_param("load_penalty")
    rx, ry = order.restaurant_point
    best = None
    best_key = None
    for rider in riders:
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        key = (distance + penalty * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Create, assign and track delivery orders."""

    def __init__(self, system):
        """Create an order manager bound to a system manager.

        Args:
            system: The SystemManager instance managing funds and riders.
        """
        self.system = system
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create an order, charge the fee, recruit if needed and assign it.

        Args:
            res_pos: ``[x, y]`` restaurant location.
            cus_pos: ``[x, y]`` customer location.

        Returns:
            Dict with keys ``order``, ``restaurant``, ``customer``,
            ``new_rider`` (bool), ``rider`` (Rider or None).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        self.system.add_funds(config.get_param("order_fee"))
        new_rider = self.system.check_recruitment()
        rider = self.assign(order)
        LOGGER.info("Order %s created; rider=%s", order.id,
                    rider.rider_id if rider else None)
        return {
            "order": order,
            "restaurant": order.restaurant_point,
            "customer": order.customer_point,
            "new_rider": new_rider is not None,
            "rider": rider,
        }

    def assign(self, order):
        """Assign an order to the best rider or queue it as pending.

        Args:
            order: The order to assign.

        Returns:
            The assigned Rider, or None if the order is pending.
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
        return rider

    def dispatch_pending(self):
        """Try to assign all pending orders.

        Recruits a rider first if none exist and funds allow it.

        Returns:
            List of ``(order, rider)`` pairs assigned in this call.
        """
        assigned = []
        if not self.pending:
            return assigned
        if not self.system.riders:
            self.system.check_recruitment()
        for order in list(self.pending):
            rider = self.assign(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    @staticmethod
    def completed_orders():
        """Return all orders with status ``completed``."""
        return [o for o in (globalvar.get_value("orders") or [])
                if o.status == "completed"]

    @staticmethod
    def active_orders():
        """Return all orders that are not yet completed."""
        return [o for o in (globalvar.get_value("orders") or [])
                if o.status != "completed"]
