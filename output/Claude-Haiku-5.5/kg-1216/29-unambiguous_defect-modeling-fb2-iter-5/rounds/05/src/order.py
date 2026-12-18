"""Order management: creation, rider assignment and completion bookkeeping."""

from __future__ import annotations

import logging
from typing import Callable, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import manhattan
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.order")

LOAD_PENALTY = 150


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order, which yields distance-first
    assignment with load balancing. Ties are broken by rider id.

    Args:
        order: The order needing a rider.

    Returns:
        The best rider, or None if no riders exist.
    """
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in globalvar.get_value("riders", []):
        distance = manhattan((rider.x, rider.y), order.restaurant)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Shared list of all orders stored in the global store.
    """

    def __init__(self) -> None:
        """Bind to the global order list, creating it if necessary."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        self.orders: List[Order] = orders

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it.

        Args:
            res_pos: Restaurant position ``[x, y]``.
            cus_pos: Customer position ``[x, y]``.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %s created", order.id)
        return order

    def remove_order(self, order: Order) -> None:
        """Remove an order that could not be dispatched.

        Args:
            order: Order to remove from the registry.
        """
        if order in self.orders:
            self.orders.remove(order)

    def assign(self, order: Order, rider: Rider) -> None:
        """Attach an order to a rider.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)

    def dispatch(
        self, order: Order, recruit: Callable[[], Optional[Rider]]
    ) -> Tuple[Optional[Rider], bool]:
        """Assign an order, recruiting a rider when none is idle.

        Args:
            order: Order to dispatch.
            recruit: Callable that recruits a new rider or returns None.

        Returns:
            A tuple ``(rider, is_new)`` where ``rider`` is the assignee (or
            None if no rider could take the order) and ``is_new`` indicates a
            freshly recruited rider.
        """
        riders = globalvar.get_value("riders", [])
        rider: Optional[Rider] = None
        is_new = False
        if not any(not existing.orders for existing in riders):
            rider = recruit()
            is_new = rider is not None
        if rider is None:
            rider = find_best_rider_for_order(order)
        if rider is None:
            return None, False
        self.assign(order, rider)
        return rider, is_new

    def completed_orders(self) -> List[Order]:
        """Return all completed orders in creation order."""
        return [order for order in self.orders if order.status == "completed"]
