"""Order management: rider matching, assignment, and settlement.

Assignment uses a distance-first strategy: the rider closest to the
restaurant is chosen. Each order already queued on a rider adds a load
penalty equal to one grid cell, so busy riders are not overloaded and work is
spread across the fleet (competitive, load-balanced assignment).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Iterable, Optional

import globalvar
from order_model import STATUS_COMPLETED, Order

if TYPE_CHECKING:  # pragma: no cover - imported for type hints only
    from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 100  # distance units added per order already queued on a rider


def manhattan(x1: int, y1: int, x2: int, y2: int) -> int:
    """Return the Manhattan distance between two points.

    Args:
        x1: First point x.
        y1: First point y.
        x2: Second point x.
        y2: Second point y.
    """
    return abs(x1 - x2) + abs(y1 - y2)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Choose the best rider for an order.

    The score of a rider is the Manhattan distance to the restaurant plus
    ``LOAD_PENALTY`` for every order already queued on that rider. Ties are
    broken by the lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders: list[Any] = globalvar.get_value("riders", []) or []
    best: Optional["Rider"] = None
    best_key: Optional[tuple[int, int]] = None
    rx, ry = order.restaurant_pos
    for rider in riders:
        score = manhattan(rider.x, rider.y, rx, ry) + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns and settles orders."""

    def create_order(self, res_pos: Any, cus_pos: Any) -> Order:
        """Create an order and store it in the global order list.

        Args:
            res_pos: Restaurant ``[x, y]``.
            cus_pos: Customer ``[x, y]``.

        Returns:
            The new Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        orders = globalvar.get_value("orders")
        orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if there are no riders.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        self.assign_to_rider(order, rider)
        return rider

    @staticmethod
    def assign_to_rider(order: Order, rider: "Rider") -> None:
        """Attach an order to a rider by appending it to ``rider.orders``.

        Args:
            order: Order to attach.
            rider: Target rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    @staticmethod
    def settle_completed(orders: Iterable[Order], fee: int) -> int:
        """Credit the delivery fee for completed orders not yet paid.

        Args:
            orders: Orders to inspect (for example, those held by riders).
            fee: Income per completed delivery.

        Returns:
            The number of orders settled in this call.
        """
        settled = 0
        for order in orders:
            if order.status == STATUS_COMPLETED and not order.paid:
                order.paid = True
                settled += 1
        if settled:
            funds = int(globalvar.get_value("funds", 0) or 0)
            globalvar.set_value("funds", funds + settled * int(fee))
            logger.info("Settled %d completed order(s)", settled)
        return settled
