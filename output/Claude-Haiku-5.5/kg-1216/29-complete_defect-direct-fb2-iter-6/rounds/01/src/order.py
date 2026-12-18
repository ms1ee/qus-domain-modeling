"""Order management: rider selection, order creation, dispatch and settlement."""

import logging
from typing import TYPE_CHECKING, List, Tuple

import globalvar
from grid import manhattan
from order_model import ORDER_COMPLETED, ORDER_PENDING, Order

if TYPE_CHECKING:
    from rider import Rider

LOAD_PENALTY = 200

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order) -> "Rider":
    """Choose the rider that should receive ``order``.

    The strategy is distance-first: the score is the Manhattan distance from
    the rider to the restaurant plus a load penalty per already-assigned
    order. This keeps the closest rider preferred while balancing the load
    among riders that are roughly equally far away.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no riders currently exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.restaurant)
        load = len(rider.orders)
        key = (distance + LOAD_PENALTY * load, distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def _list(key: str) -> list:
    """Return the list stored under ``key``, creating it when missing."""
    values = globalvar.get_value(key)
    if values is None:
        values = []
        globalvar.set_value(key, values)
    return values


class OrderManager:
    """Create, dispatch and settle orders using the global variable store."""

    def create_order(self, res_pos, cus_pos, tick: int) -> Order:
        """Create an order, register it and queue it for dispatch.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).
            tick: Current simulation tick.

        Returns:
            The newly created pending Order.
        """
        order = Order(res_pos, cus_pos, start_tick=tick)
        _list("orders").append(order)
        _list("pending_orders").append(order)
        _list("unsettled_orders").append(order)
        return order

    def dispatch_pending(self, tick: int) -> List[Tuple[Order, "Rider"]]:
        """Assign every pending order to the best available rider.

        Orders that cannot be assigned (no riders exist) stay pending.

        Returns:
            A list of (order, rider) pairs assigned during this call.
        """
        pending = _list("pending_orders")
        assigned: List[Tuple[Order, "Rider"]] = []
        remaining = []
        for order in pending:
            if order.status != ORDER_PENDING:
                continue
            rider = find_best_rider_for_order(order)
            if rider is None:
                remaining.append(order)
                continue
            order.assign_to(rider.rider_id)
            order.assigned_tick = tick
            rider.orders.append(order)
            assigned.append((order, rider))
            logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        pending[:] = remaining
        return assigned

    def settle_completed(self, fee: int) -> int:
        """Credit ``fee`` for every newly completed order.

        Returns:
            The total amount credited during this call.
        """
        unsettled = _list("unsettled_orders")
        total = 0
        remaining = []
        for order in unsettled:
            if order.status == ORDER_COMPLETED and not order.settled:
                order.settled = True
                total += int(fee)
            elif order.status != ORDER_COMPLETED:
                remaining.append(order)
        unsettled[:] = remaining
        return total
