"""Order management: creation, assignment and best-rider selection.

Assignment strategy: the closest rider wins (distance-first). Ties are
broken by the smaller number of queued orders (load balancing) and then by
the lower rider ID.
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

MAX_ORDERS_PER_RIDER = 3

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Select the closest rider for an order.

    Riders already holding ``MAX_ORDERS_PER_RIDER`` orders are only used when
    no other rider is available. Among the candidates the rider with the
    smallest Manhattan distance to the restaurant wins; ties go to the rider
    with fewer queued orders, then to the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    candidates = [r for r in riders if len(r.orders) < MAX_ORDERS_PER_RIDER]
    if not candidates:
        candidates = list(riders)
    return min(
        candidates,
        key=lambda r: (manhattan(r.position, order.res_pos),
                       len(r.orders), r.rider_id),
    )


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
