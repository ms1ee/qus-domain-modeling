"""Order management and rider assignment.

:func:`find_best_rider_for_order` implements the distance-first assignment
strategy: the rider nearest to the restaurant (Manhattan distance along the
street grid) is chosen, with the number of current orders used as the
tie-breaker, so that the least loaded of equally close riders is preferred.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

import globalvar
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from path_planner import manhattan_distance

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    Riders are ranked by Manhattan distance from their current position to
    the order's restaurant (distance-first). Ties are broken by the number of
    active orders (fewest first) and then by rider id.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no rider exists yet.
    """
    riders: list["Rider"] = globalvar.get_value("riders", [])
    if not riders:
        return None

    def ranking(rider: "Rider") -> tuple[int, int, int]:
        """Build the sort key for a rider candidate."""
        distance = manhattan_distance(rider.position, order.restaurant_pos)
        load = len(rider.active_orders())
        return (distance, load, rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates, tracks, and assigns orders.

    Attributes:
        orders: All orders created in this session, in creation order. The
            list is shared through the global variable store under "orders".
    """

    def __init__(self) -> None:
        """Bind to the shared order list held in the global store."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        self.orders: list[Order] = orders

    def create_order(self, res_pos: tuple[int, int], cus_pos: tuple[int, int]) -> Order:
        """Create a new pending order and store it.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order #%d created: restaurant=%s customer=%s",
                    order.id, order.restaurant_pos, order.customer_pos)
        return order

    def pending_orders(self) -> list[Order]:
        """Return orders that have not been assigned to any rider."""
        return [order for order in self.orders if order.status == STATUS_PENDING]

    def completed_orders(self) -> list[Order]:
        """Return orders that have been delivered."""
        return [order for order in self.orders if order.status == STATUS_COMPLETED]

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given id, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign(self, order: Order, rider: "Rider") -> None:
        """Assign an order to a rider by appending it to the rider's orders.

        Args:
            order: The pending order.
            rider: The rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
