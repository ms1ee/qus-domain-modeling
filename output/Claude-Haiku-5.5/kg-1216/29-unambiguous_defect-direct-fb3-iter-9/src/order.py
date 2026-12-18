"""Order management and intelligent rider assignment.

Assignment strategy (distance-first with load balancing):
    score = Manhattan distance from the rider to the restaurant access node
            + LOAD_PENALTY * number of orders already held by the rider
The rider with the lowest score that still has capacity wins.
"""

import logging
from typing import List, Optional

import globalvar
from grid import MAP_SIZE, manhattan
from order_model import Order

logger = logging.getLogger("dispatch.order")

MAX_LOAD_PER_RIDER = 3
LOAD_PENALTY = 150


def find_best_rider_for_order(order: Order):
    """Select the best rider for ``order``.

    Args:
        order: Order that needs a rider.

    Returns:
        The chosen :class:`rider.Rider`, or None if every rider is at
        capacity or there are no riders.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_LOAD_PER_RIDER:
            continue
        score = manhattan(rider.position, order.restaurant_node) \
            + LOAD_PENALTY * load
        if best_score is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns, and tracks orders."""

    @property
    def orders(self) -> List[Order]:
        """The global list of all orders (creates it when missing)."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new order.

        Args:
            res_pos: ``(x, y)`` of the restaurant (0-800).
            cus_pos: ``(x, y)`` of the customer (0-800).

        Returns:
            The newly created :class:`order_model.Order`.

        Raises:
            ValueError: If a coordinate is outside the 0-800 range.
        """
        for value in (*res_pos, *cus_pos):
            if not 0 <= int(value) <= MAP_SIZE:
                raise ValueError(f"coordinate {value} outside 0-{MAP_SIZE}")
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign(self, order: Order, rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)

    def reject(self, order: Order, reason: str) -> None:
        """Mark an order as rejected.

        Args:
            order: Order that could not be served.
            reason: Explanation for the rejection.
        """
        order.reject(reason)
        logger.warning("Rejected order %s: %s", order.id, reason)

    def all_orders(self) -> List[Order]:
        """Return a copy of all orders, oldest first."""
        return list(self.orders)

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.orders
                if o.status not in ("completed", "rejected")]

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id``, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def average_efficiency(self) -> Optional[float]:
        """Return the mean delivery efficiency of completed orders."""
        values = [o.efficiency for o in self.orders
                  if o.status == "completed" and o.efficiency is not None]
        if not values:
            return None
        return sum(values) / len(values)
