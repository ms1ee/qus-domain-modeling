"""Order creation, rider assignment and dispatch.

``find_best_rider_for_order`` selects a rider by a distance-first score with a
load penalty, which balances work across riders. ``OrderManager`` creates
orders, recruits riders when the best candidate is busy, and queues orders
when no rider can be obtained.
"""

import logging
from typing import Any, Optional, Sequence

import globalvar
import system
from order_model import Order
from path_planner import manhattan

LOAD_PENALTY = 300

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the most suitable rider for ``order``.

    Score = Manhattan distance from the rider to the restaurant plus
    ``LOAD_PENALTY`` for every order the rider already carries. Ties are
    broken by the lower rider id.

    Args:
        order: The order to be assigned.

    Returns:
        The best ``Rider``, or None if no rider exists.
    """
    riders = globalvar.get_list("riders")
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, dispatches and retries orders."""

    def create_order(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> Order:
        """Create an order and register it in the order list.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            The new ``Order``.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_list("orders").append(order)
        logger.info("Order %d created", order.id)
        return order

    def dispatch(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to a rider, recruiting one if needed.

        A new rider is recruited when there is no rider or the best candidate
        is already busy and the recruitment rules allow it. If no rider can be
        obtained the order is placed in the pending queue.

        Args:
            order: The order to dispatch.

        Returns:
            The rider the order was assigned to, or None if it is pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None or rider.orders:
            system.SystemManager.recruit_rider()
            rider = find_best_rider_for_order(order)
        if rider is None:
            order.set_status("pending")
            globalvar.get_list("pending_orders").append(order)
            logger.warning("Order %d queued: no rider available", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def retry_pending(self) -> int:
        """Try to dispatch every pending order once.

        Returns:
            The number of orders that were assigned.
        """
        pending = globalvar.get_list("pending_orders")
        items = list(pending)
        pending.clear()
        assigned = 0
        for order in items:
            if self.dispatch(order) is not None:
                assigned += 1
        return assigned
