"""Order assignment: closest-rider selection and order dispatch."""

import logging
import math
from typing import TYPE_CHECKING, Optional

import globalvar
from order_model import Order, STATUS_COMPLETED

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Find the rider closest to the order's restaurant.

    Distance is Euclidean: ``sqrt((rider_x - rx)^2 + (rider_y - ry)^2)``.
    Riders already holding ``MAX_ORDERS_PER_RIDER`` orders are skipped for
    load balancing. Ties are broken by the lighter load, then by rider ID.

    Args:
        order: Order to be assigned.

    Returns:
        The best available Rider, or None when no rider can accept the order.
    """
    riders = globalvar.get_value("riders") or []
    rx, ry = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        distance = math.hypot(rider.x - rx, rider.y - ry)
        key = (round(distance, 6), load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders in the global store."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order, register it and mark it as pending.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order, rider: "Rider") -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's orders.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Assigned order #%d to R%d", order.id, rider.rider_id)

    def dispatch_pending(self) -> int:
        """Assign every pending order that has an available rider.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in list(globalvar.get_value("pending_orders") or []):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign_order(order, rider)
            assigned += 1
        return assigned

    @staticmethod
    def pending_count() -> int:
        """Return the number of orders waiting for assignment."""
        return len(globalvar.get_value("pending_orders") or [])

    @staticmethod
    def completed_count() -> int:
        """Return the number of completed orders."""
        return sum(1 for order in globalvar.get_value("orders") or []
                   if order.status == STATUS_COMPLETED)
