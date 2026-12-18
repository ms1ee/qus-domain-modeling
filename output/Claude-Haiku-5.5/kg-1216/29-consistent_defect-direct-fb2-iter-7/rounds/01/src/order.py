"""Order assignment and lifecycle management."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order

logger = logging.getLogger("dispatch.order")


def euclidean_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return the Euclidean distance between two points.

    Args:
        x1, y1: First point.
        x2, y2: Second point.
    """
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order):
    """Choose the rider that should receive ``order``.

    Selection rule: the rider with the fewest current (non-completed)
    orders wins; ties are broken by the distance from the rider to the
    restaurant, using ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``.

    Args:
        order: The order needing a rider.

    Returns:
        The selected :class:`rider.Rider`, or ``None`` when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    restaurant_x, restaurant_y = order.res_pos
    return min(
        riders,
        key=lambda rider: (
            len(rider.active_orders()),
            euclidean_distance(rider.x, rider.y, restaurant_x, restaurant_y),
        ),
    )


class OrderManager:
    """Create, assign and track orders.

    The manager stores orders in the global ``"orders"`` history list and
    unassigned orders in the global ``"pending_orders"`` list.
    """

    def create_order(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Order:
        """Create an order and place it in the pending queue.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order %s created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign(self, order: Order, rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to ``rider.orders``.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)

    def assign_pending(self) -> List[Tuple[Order, object]]:
        """Assign as many pending orders as possible, oldest first.

        Returns:
            A list of ``(order, rider)`` pairs assigned in this call.
        """
        pending = globalvar.get_value("pending_orders")
        assignments = []
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            pending.remove(order)
            assignments.append((order, rider))
        return assignments

    def completed_orders(self) -> List[Order]:
        """Return all completed orders from the history list."""
        return [order for order in globalvar.get_value("orders") if order.status == "completed"]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by ID.

        Args:
            order_id: Identifier to search for.

        Returns:
            The matching order or ``None``.
        """
        for order in globalvar.get_value("orders"):
            if order.id == order_id:
                return order
        return None
