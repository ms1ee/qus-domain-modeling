"""Order management: creation, rider assignment and queueing."""

import logging
from typing import List, Optional, Tuple, TYPE_CHECKING

import config
import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Return the best rider for ``order``.

    The score of each rider is its Manhattan distance to the restaurant plus
    a load penalty per already-assigned order. This favours the closest
    rider while balancing load among riders.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    penalty = config.get("load_penalty")
    best = None
    best_score = None
    for rider in riders:
        score = rider.distance_to(order.res_center) + len(rider.orders) * penalty
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, keeps the order list and assigns riders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order, register it and place it in the pending queue.

        Args:
            res_pos: (restaurant_x, restaurant_y) integers in 0-800.
            cus_pos: (customer_x, customer_y) integers in 0-800.

        Returns:
            The created Order.

        Raises:
            TypeError / ValueError: On invalid coordinates.
        """
        order = Order(res_pos, cus_pos)
        orders = globalvar.get_value("orders")
        orders.append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order #%s created", order.id)
        return order

    def assign(self, order: Order) -> Optional["Rider"]:
        """Assign a single pending order to the best rider.

        Returns:
            The assigned Rider, or None if no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order #%s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Try to assign every pending order.

        Returns:
            List of (order, rider) pairs that were assigned in this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned: List[Tuple[Order, "Rider"]] = []
        remaining: List[Order] = []
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                remaining.append(order)
                continue
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            assigned.append((order, rider))
            logger.info("Order #%s assigned to rider %s", order.id, rider.rider_id)
        pending[:] = remaining
        return assigned

    def completed_orders(self) -> List[Order]:
        """Return all orders with status "completed"."""
        return [o for o in (globalvar.get_value("orders") or [])
                if o.status == "completed"]

    def active_orders(self) -> List[Order]:
        """Return all orders that have not been completed yet."""
        return [o for o in (globalvar.get_value("orders") or [])
                if o.status != "completed"]
