"""Order management: creation, rider assignment and completion bookkeeping."""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence

import globalvar
from order_model import Order, parse_order_coordinates
from path_planner import manhattan

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the most suitable rider for ``order``.

    The score is the street distance from the rider's current position to the
    restaurant plus a load penalty per order the rider already carries. The
    lowest score wins (ties are broken by rider id). This is distance-first
    assignment with load balancing.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no rider is in service.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position(), order.restaurant)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, tracks and closes out orders."""

    def __init__(self) -> None:
        self.completed_count: int = 0
        self.total_time_taken: int = 0
        self.total_distance: float = 0.0
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self) -> List[Order]:
        """All orders created in this session (shared global list)."""
        return globalvar.get_value("orders", [])

    def create_order(self, values: Sequence[int]) -> Order:
        """Validate raw coordinates and create a new order.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order (registered in the global order list).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = parse_order_coordinates(values)
        order = Order((rx, ry), (cx, cy))
        self.orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def discard(self, order: Order) -> None:
        """Remove an order that could not be dispatched."""
        if order in self.orders:
            self.orders.remove(order)

    def handle_completed(self, order: Order) -> None:
        """Record statistics for a delivered order.

        Args:
            order: An order whose status is completed.
        """
        self.completed_count += 1
        self.total_time_taken += order.time_taken
        self.total_distance += order.distance
        logger.info(
            "Order %d completed at tick %s (%d ticks, efficiency %.2f)",
            order.id, order.completion_time, order.time_taken, order.efficiency,
        )

    def average_delivery_time(self) -> Optional[float]:
        """Return the mean ticks per completed order, or None if none completed."""
        if self.completed_count == 0:
            return None
        return self.total_time_taken / self.completed_count
