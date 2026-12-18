"""Order assignment and order bookkeeping."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import globalvar
from grid_map import manhattan
from order_model import (STATUS_COMPLETED, STATUS_CREATED, STATUS_WAITING,
                         Order)

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)

MAX_ACTIVE_ORDERS_PER_RIDER = 2
LOAD_PENALTY = 300  # distance-equivalent penalty per already-assigned order


def find_best_rider_for_order(order: Order) -> Rider | None:
    """Select the best rider for ``order``.

    The strategy is distance-first: the score is the Manhattan distance from
    the rider to the restaurant plus a load penalty per assigned order. Riders
    already holding the maximum number of orders are skipped. Ties are broken
    by the lower rider id.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders") or []
    best: Rider | None = None
    best_score = 0
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_ACTIVE_ORDERS_PER_RIDER:
            continue
        score = manhattan((rider.x, rider.y), order.restaurant)
        score += LOAD_PENALTY * load
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: list[Order] = []

    def create_order(self, res_pos: Any, cus_pos: Any, now: int) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.
            now: Current simulated tick, stored as the start time.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        order.start_time = now
        self.orders.append(order)
        return order

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to ``rider.orders``."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s.", order.id, rider.rider_id)

    def unassigned_orders(self) -> list[Order]:
        """Return orders that still need a rider."""
        return [o for o in self.orders
                if o.status in (STATUS_CREATED, STATUS_WAITING)]

    def active_orders(self) -> list[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self) -> list[Order]:
        """Return completed orders."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def find_order(self, order_id: int) -> Order | None:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def efficiency_summary(self) -> dict[str, float]:
        """Return aggregate delivery efficiency for completed orders."""
        done = self.completed_orders()
        if not done:
            return {"completed": 0, "avg_time_taken": 0.0,
                    "avg_distance": 0.0}
        times = [o.time_taken or 0 for o in done]
        dists = [o.distance for o in done]
        return {
            "completed": len(done),
            "avg_time_taken": sum(times) / len(times),
            "avg_distance": sum(dists) / len(dists),
        }
