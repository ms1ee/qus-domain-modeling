"""Order management and rider assignment logic."""

import logging
from typing import List, Optional

import globalvar
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger(__name__)

DEFAULT_LOAD_PENALTY = 150


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Choose the best rider for ``order``.

    The score is the Manhattan distance from the rider's current position to
    the restaurant plus a load penalty for each order already queued on that
    rider. Lower scores win, and ties go to the lower rider id. This favours
    the closest rider while spreading load across the fleet.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    config = globalvar.get_value("config") or {}
    penalty = int(config.get("load_penalty", DEFAULT_LOAD_PENALTY))

    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_center)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant ``(x, y)`` coordinates.
            cus_pos: Customer ``(x, y)`` coordinates.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order: Order):
        """Assign ``order`` to the best available rider.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def try_assign_pending(self) -> None:
        """Retry assignment for orders that could not be assigned earlier."""
        for order in list(self.pending):
            if self.assign_order(order) is not None:
                self.pending.remove(order)

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]
