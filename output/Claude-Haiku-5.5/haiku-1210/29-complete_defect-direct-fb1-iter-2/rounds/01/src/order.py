"""Order management: creation, assignment and best-rider selection.

Assignment strategy: the closest rider is preferred. Each queued order adds
a load penalty, so busy riders are only chosen when they are much closer,
which balances the workload among riders.
"""

import logging
from typing import Any, List, Optional, Sequence

try:
    from . import globalvar
    from .order_model import Order
    from .path_planner import manhattan, validate_coordinate
except ImportError:  # loaded as a top-level module
    import globalvar  # type: ignore
    from order_model import Order  # type: ignore
    from path_planner import manhattan, validate_coordinate  # type: ignore

LOAD_PENALTY = 100
MAX_ORDERS_PER_RIDER = 3

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Select the best rider for an order.

    Score = Manhattan distance from the rider to the restaurant plus
    ``LOAD_PENALTY`` for each order already queued on the rider. Riders at
    ``MAX_ORDERS_PER_RIDER`` are skipped. Ties go to the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None when no rider can take the order.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        score = manhattan(rider.position, order.res_pos) + \
            LOAD_PENALTY * len(rider.orders)
        if (best is None or score < best_score or
                (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        pending: Orders waiting for a rider.
    """

    def __init__(self) -> None:
        self.pending: List[Order] = []

    @property
    def orders(self) -> List[Order]:
        """Return the full order history from global storage."""
        return globalvar.get_value("orders")

    def create_order(self, coordinates: Sequence[int]) -> Order:
        """Create and register an order from four integer coordinates.

        Args:
            coordinates: ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` with values in 0-800.

        Returns:
            The newly created pending Order.

        Raises:
            ValueError: If the count or a value is invalid.
            TypeError: If a value is not an integer.
        """
        if len(coordinates) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        values = [validate_coordinate(v) for v in coordinates]
        order = Order(values[0:2], values[2:4])
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign(self, order: Order) -> Optional[Any]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider receiving the order, or None if no rider is available
            (the order stays pending).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order #%d assigned to rider #%d", order.id,
                    rider.rider_id)
        return rider

    def assign_pending(self) -> int:
        """Try to assign every pending order, oldest first.

        Returns:
            Number of orders assigned.
        """
        assigned = 0
        for order in list(self.pending):
            if self.assign(order) is None:
                break
            assigned += 1
        return assigned
