"""Order management: creation, assignment and completion bookkeeping.

``find_best_rider_for_order`` implements the distance-first strategy: the
rider with the smallest score wins, where score is the Manhattan distance to
the restaurant plus a load penalty per already-assigned order. This balances
closeness against workload.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

from globalvar import get_value
from order_model import Order
from path_planner import manhattan

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger("dispatch.order")

LOAD_PENALTY = 100


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    Strategy: closest rider first, with a load-balancing penalty for riders that
    already hold orders.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None when no riders exist yet.
    """
    riders = get_value("riders") or []
    best: Optional["Rider"] = None
    best_score = None
    for rider in riders:
        score = manhattan(rider.position, order.restaurant_pos) + LOAD_PENALTY * len(rider.orders)
        if best_score is None or score < best_score or (
                score == best_score and rider.rider_id < best.rider_id):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created in this session.
        pending: Orders still waiting for a rider.
        order_counter: Number of orders created.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []
        self.order_counter: int = 0

    def create_order(self, restaurant_pos: Any, customer_pos: Any) -> Order:
        """Create and register a new order.

        Args:
            restaurant_pos: ``(x, y)`` restaurant location (0-800).
            customer_pos: ``(x, y)`` customer location (0-800).

        Returns:
            The newly created Order, initially pending.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        self.pending.append(order)
        self.order_counter += 1
        logger.info("Created order #%s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best available rider.

        Args:
            order: Pending order to assign.

        Returns:
            The rider that accepted the order, or None if no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.accept_order(order)
        if order in self.pending:
            self.pending.remove(order)
        return rider

    def dispatch_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assigned: List[Tuple[Order, "Rider"]] = []
        for order in list(self.pending):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def record_completions(self, completed: List[Order]) -> None:
        """Log completed orders with their efficiency data.

        Args:
            completed: Orders delivered during the last tick(s).
        """
        for order in completed:
            logger.info("Order #%s completed in %s ticks, distance %.1f",
                        order.id, order.time_taken, order.distance)

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given id, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    @property
    def active_orders(self) -> List[Order]:
        """Orders that have not yet been completed."""
        return [order for order in self.orders if order.status != "completed"]
