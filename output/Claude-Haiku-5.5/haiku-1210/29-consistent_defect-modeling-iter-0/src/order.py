"""Order management: creation, rider assignment and dispatch."""

from __future__ import annotations

import logging
import math
from typing import List, Optional, Tuple

from globalvar import get_value, set_value
from order_model import ORDER_COMPLETED, ORDER_PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    The rider with the fewest active orders wins. Ties are broken by the
    Euclidean distance ``sqrt((rider_x - restaurant_x)^2 +
    (rider_y - restaurant_y)^2)``, then by rider id.

    Args:
        order: Order that needs a rider.

    Returns:
        The chosen rider, or None if no rider exists.
    """
    riders = get_value("riders", [])
    if not riders:
        return None

    def ranking(rider: Rider) -> Tuple[int, float, int]:
        load = len(rider.active_orders())
        distance = math.sqrt((rider.x - order.restaurant_x) ** 2
                             + (rider.y - order.restaurant_y) ** 2)
        return (load, distance, rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates orders, assigns them to riders and tracks completion."""

    def __init__(self) -> None:
        """Bind to the global order list, creating it when missing."""
        orders = get_value("orders")
        if orders is None:
            orders = []
            set_value("orders", orders)
        self.orders: List[Order] = orders

    def create_order(self, res_pos: Tuple[int, int],
                     cus_pos: Tuple[int, int]) -> Order:
        """Create a pending order and register it.

        Args:
            res_pos: Restaurant ``(x, y)`` input coordinates.
            cus_pos: Customer ``(x, y)`` input coordinates.

        Returns:
            The new pending order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders still waiting for a rider."""
        return [o for o in self.orders if o.status == ORDER_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.orders if o.status == ORDER_COMPLETED]

    def get_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by identifier."""
        return next((o for o in self.orders if o.id == order_id), None)

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        Args:
            order: Pending order.

        Returns:
            The rider that received the order, or None when no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        return rider

    def process_pending(self) -> List[Tuple[Order, Rider, bool]]:
        """Assign every pending order, recruiting riders when required.

        For each pending order the system is asked whether a new rider
        should be recruited (pending orders exceed idle riders and funds
        allow it). Orders that still cannot be assigned remain pending and
        are retried on the next call.

        Returns:
            A list of ``(order, rider, recruited)`` tuples for orders that
            were assigned during this call.
        """
        system = get_value("system")
        results: List[Tuple[Order, Rider, bool]] = []
        for order in list(self.pending_orders()):
            recruited = False
            if system is not None:
                pending_count = len(self.pending_orders())
                recruited = system.maybe_recruit(pending_count) is not None
            rider = self.assign(order)
            if rider is None:
                logger.warning("Order %d remains pending: no rider", order.id)
                continue
            results.append((order, rider, recruited))
        return results
