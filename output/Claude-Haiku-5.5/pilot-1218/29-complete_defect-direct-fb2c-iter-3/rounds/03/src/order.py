"""Order assignment and management.

Assignment strategy: the closest rider (by Manhattan distance to the
restaurant) wins, with a penalty per already-queued order so that work is
spread across riders (load balancing). Orders that cannot be assigned remain
in the pending queue and are retried on every tick.
"""

import logging
from typing import Any, List, Optional

import globalvar
from config import SETTINGS
from order_model import STATUS_COMPLETED, Order
from path_planner import manhattan

logger = logging.getLogger("dispatch")


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Return the best rider for ``order`` or None if no rider exists.

    The score of each rider is ``distance_to_restaurant + load_penalty *
    queued_orders``; the lowest score wins, ties are broken by rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The selected ``Rider`` object, or None when no riders are available.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position(), order.res_pos)
        key = (distance + len(rider.orders) * SETTINGS["load_penalty"], rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, queues, assigns and tracks orders."""

    def create_order(self, res_pos: List[int], cus_pos: List[int]) -> Order:
        """Validate coordinates, create an order and add it to the history.

        Args:
            res_pos: Restaurant ``[x, y]`` in 0-800.
            cus_pos: Customer ``[x, y]`` in 0-800.

        Returns:
            The newly created order (status ``pending``).
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Created order #%s", order.id)
        return order

    def try_assign(self, order: Order) -> Optional[Any]:
        """Assign ``order`` to the best rider if one is available.

        Returns:
            The rider the order was assigned to, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%s assigned to rider R%s", order.id, rider.rider_id)
        return rider

    def enqueue(self, order: Order) -> List[Order]:
        """Add ``order`` to the pending queue and try to assign pending orders.

        Returns:
            Orders that were assigned during this call.
        """
        globalvar.get_value("pending_orders").append(order)
        return self.assign_pending()

    def assign_pending(self) -> List[Order]:
        """Assign pending orders in FIFO order where riders are available.

        Returns:
            The list of orders assigned during this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned: List[Order] = []
        remaining: List[Order] = []
        for order in list(pending):
            if order.status == STATUS_COMPLETED:
                continue
            if self.try_assign(order) is None:
                remaining.append(order)
            else:
                assigned.append(order)
        pending[:] = remaining
        return assigned
