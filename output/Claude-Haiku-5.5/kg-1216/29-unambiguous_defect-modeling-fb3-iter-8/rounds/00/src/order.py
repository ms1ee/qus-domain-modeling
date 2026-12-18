"""Order assignment and order management.

Provides the distance-first rider selection strategy with a load penalty,
and the OrderManager that creates, assigns, cancels and queries orders.
"""

import logging
from typing import List, Optional, Sequence

import globalvar
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200
_planner = PathPlanner()


def _manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score is the distance from the rider to the restaurant plus a load
    penalty for each order the rider already carries. Lower scores win, and
    ties go to the lower rider id. This favours nearby riders while
    balancing load across the fleet.

    Args:
        order: The order that needs a rider.

    Returns:
        The best Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = _manhattan(rider.position, order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns, cancels and queries delivery orders.

    The order list is stored in the global variable ``"orders"`` so that all
    modules share the same history.

    Attributes:
        order_count: Number of orders created by this manager.
    """

    def __init__(self) -> None:
        """Create an order manager with an empty counter."""
        self.order_count = 0

    @property
    def orders(self) -> List[Order]:
        """Full order history, including completed orders."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant position ``(x, y)``.
            cus_pos: Customer position ``(x, y)``.

        Returns:
            The newly created Order, stamped with the current tick and the
            planned street distance.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        order.start_time = int(globalvar.get_value("current_tick") or 0)
        route = _planner.plan(order.res_pos, order.cus_pos)
        order.distance = PathPlanner.path_length(route)
        self.orders.append(order)
        self.order_count += 1
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order, rider: Rider) -> Rider:
        """Assign a pending order to a rider.

        Args:
            order: Pending order to assign.
            rider: Rider receiving the order.

        Returns:
            The rider that received the order.

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != STATUS_PENDING:
            raise ValueError(f"order {order.id} is already {order.status}")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order: Order) -> None:
        """Remove a pending order from the history.

        Args:
            order: Order to cancel. Only pending orders can be cancelled.

        Raises:
            ValueError: If the order is no longer pending.
        """
        if order.status != STATUS_PENDING:
            raise ValueError("only pending orders can be cancelled")
        if order in self.orders:
            self.orders.remove(order)
        self.order_count = max(0, self.order_count - 1)

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed.

        Returns:
            List of active orders.
        """
        return [order for order in self.orders
                if order.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been completed.

        Returns:
            List of completed orders.
        """
        return [order for order in self.orders
                if order.status == STATUS_COMPLETED]
