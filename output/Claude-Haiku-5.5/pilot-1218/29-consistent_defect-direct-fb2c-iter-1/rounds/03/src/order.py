"""Order creation, rider assignment and order lifecycle management."""
import logging
import math

import globalvar
from order_model import Order
from path_planner import MAP_SIZE

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    Strategy: distance-first. The rider with the smallest Euclidean distance
    to the restaurant is chosen, using the formula
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).
    Ties are broken by the fewest active orders, then by rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    rest_x, rest_y = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        load = len(rider.active_orders())
        key = (distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks history."""

    @staticmethod
    def _validate_point(point):
        """Validate a coordinate pair; raise ValueError when out of range."""
        x, y = point
        for value in (x, y):
            if not isinstance(value, int) or not 0 <= value <= 1000:
                raise ValueError(f"coordinate {value} is not an integer in 0-1000")

    def create_order(self, res_pos, cus_pos):
        """Create an order, register it and add it to the pending queue.

        Args:
            res_pos: Restaurant coordinates (x, y), integers 0-1000.
            cus_pos: Customer coordinates (x, y), integers 0-1000.

        Returns:
            The created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        self._validate_point(res_pos)
        self._validate_point(cus_pos)
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def pending_count(self):
        """Return the number of orders waiting for a rider."""
        return len(globalvar.get_value("pending_orders", []))

    def assign_order(self, order):
        """Assign an order to the best rider.

        The order is appended to the rider's order list and removed from the
        pending queue. The rider's own move() will record acceptance.

        Args:
            order: Order to assign.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign every pending order.

        Returns:
            List of (order, rider) tuples for orders assigned in this call.
        """
        assigned = []
        for order in list(globalvar.get_value("pending_orders", [])):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def all_orders(self):
        """Return every order ever created, in creation order."""
        return list(globalvar.get_value("orders", []))

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
