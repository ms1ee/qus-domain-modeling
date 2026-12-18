"""Order assignment: closest-rider selection with load balancing."""

import logging
from typing import Optional

from globalvar import get_value
from grid_map import manhattan
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order) -> Optional["Rider"]:
    """Return the best rider for ``order`` using a distance-first strategy.

    Each rider is scored as ``distance(rider, restaurant) + penalty * load``
    where ``load`` is the number of orders the rider already holds. The
    lowest score wins, so the closest rider is preferred while busy riders
    are penalised to balance the load.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None when no rider exists.
    """
    riders = get_value("riders") or []
    config = get_value("config") or {}
    penalty = int(config.get("load_penalty", 200))
    best = None
    best_score = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + penalty * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns, settles and cancels orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list."""
        order = Order(res_pos, cus_pos)
        get_value("orders").append(order)
        logger.info("order %s created: %s -> %s", order.id, order.res_raw, order.cus_raw)
        return order

    def assign(self, order: Order):
        """Assign ``order`` to the best rider.

        Returns:
            The rider the order was appended to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def cancel(self, order: Order) -> None:
        """Remove an order that could not be assigned."""
        order.status = "cancelled"
        orders = get_value("orders")
        if order in orders:
            orders.remove(order)

    def settle_completed(self) -> int:
        """Credit the delivery fee for newly completed orders.

        Returns:
            Number of orders settled in this call.
        """
        config = get_value("config") or {}
        fee = int(config.get("delivery_fee", 100))
        settled = 0
        for order in get_value("orders") or []:
            if order.status == "completed" and not order.fee_settled:
                order.fee_settled = True
                set_funds(get_value("funds", 0) + fee)
                settled += 1
        return settled


def set_funds(value: int) -> None:
    """Store the system fund balance in the global store."""
    from globalvar import set_value

    set_value("funds", int(value))
