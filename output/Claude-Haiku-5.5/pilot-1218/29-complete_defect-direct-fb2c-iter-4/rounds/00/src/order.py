"""Order assignment: rider selection, dispatch and the order manager."""

import logging
from typing import List, Optional

from globalvar import get_value
from order_model import Order, STATUS_COMPLETED
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 100  # extra score per already-assigned order (load balancing)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the best rider for an order.

    The strategy is closest-rider-first. Each candidate is scored by its street
    distance to the restaurant plus a penalty per already-assigned order, so
    busy riders are only chosen when they are much closer than idle ones.
    Ties are broken by the lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist in the system.
    """
    riders = get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.res_pos)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, restaurant_point, customer_point) -> Order:
        """Create an order and register it in the global order history.

        Args:
            restaurant_point: [restaurant_x, restaurant_y] in 0-800.
            customer_point: [customer_x, customer_y] in 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(restaurant_point, customer_point,
                      created_at=int(get_value("tick", 0) or 0))
        get_value("orders").append(order)
        logger.info("order %d created", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.

        Raises:
            ValueError: If the order is already completed.
        """
        if order.status == STATUS_COMPLETED:
            raise ValueError("order %d is already completed" % order.id)
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def submit_order(self, order: Order) -> Optional[Rider]:
        """Assign an order, or queue it as pending when no rider is available.

        Args:
            order: The order to submit.

        Returns:
            The assigned Rider, or None if the order was queued.
        """
        rider = self.assign_order(order)
        if rider is None:
            pending = get_value("pending_orders")
            if order not in pending:
                pending.append(order)
            logger.warning("no rider available; order %d queued", order.id)
        return rider

    def dispatch_pending(self) -> List[Order]:
        """Try to assign queued orders in arrival order.

        Returns:
            The list of orders that were assigned during this call.
        """
        assigned: List[Order] = []
        pending = get_value("pending_orders")
        for order in list(pending):
            if self.assign_order(order) is None:
                break
            pending.remove(order)
            assigned.append(order)
        return assigned

    def pending_orders(self) -> list:
        """Return a copy of the pending order queue."""
        return list(get_value("pending_orders"))

    def all_orders(self) -> list:
        """Return a copy of every order created in this session."""
        return list(get_value("orders"))
