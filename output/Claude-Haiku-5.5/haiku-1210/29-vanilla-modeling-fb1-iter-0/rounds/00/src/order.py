"""Order assignment: nearest-idle-rider selection and order management."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import ASSIGNED, PENDING, Order
from rider import Rider

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Return the closest idle rider for an order (distance-first strategy).

    Distance is the Euclidean distance between the rider and the restaurant:
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    Ties are broken by fewer assigned orders (load balancing), then by rider
    ID for determinism.

    Args:
        order: The pending order to assign.

    Returns:
        The best idle Rider, or None if no rider is currently idle.
    """
    riders = globalvar.get_value("riders", []) or []
    candidates = [rider for rider in riders if rider.is_idle()]
    if not candidates:
        return None
    rx, ry = order.res_pos
    return min(
        candidates,
        key=lambda r: (
            math.hypot(r.x - rx, r.y - ry),
            len(r.orders),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, tracks and dispatches orders stored in the global store."""

    def __init__(self) -> None:
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self) -> List[Order]:
        """Return the list of all orders ever created."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Order:
        """Create a pending order and store it.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def all_orders(self) -> List[Order]:
        """Return all orders (alias used by consistency checks)."""
        return list(self.orders)

    def pending_orders(self) -> List[Order]:
        """Return orders that are waiting for a rider."""
        return [order for order in self.orders if order.status == PENDING]

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned but not yet completed."""
        return [order for order in self.orders if order.status == ASSIGNED]

    def assign_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign pending orders, in creation order, to the best idle riders.

        Returns:
            List of ``(order, rider)`` pairs that were assigned.
        """
        assigned: List[Tuple[Order, Rider]] = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            assigned.append((order, rider))
            LOGGER.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return assigned
