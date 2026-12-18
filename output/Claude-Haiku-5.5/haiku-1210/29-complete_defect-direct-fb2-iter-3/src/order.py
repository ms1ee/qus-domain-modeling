"""Order management: creation, assignment, completion and rider choice."""

import logging

import config
import globalvar
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order) -> "Rider":
    """Choose the best rider for an order.

    The primary criterion is the closest rider (Manhattan distance from
    the rider's current position to the restaurant). Each order already
    queued on a rider adds ``LOAD_PENALTY`` to its score, which balances
    the load between competing riders.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.restaurant)
        score = distance + config.LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and completes orders."""

    @staticmethod
    def create_order(res_pos, cus_pos) -> Order:
        """Create an order and queue it as pending.

        Args:
            res_pos: Restaurant ``(x, y)`` integers 0-800.
            cus_pos: Customer ``(x, y)`` integers 0-800.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("order %s created", order.id)
        return order

    @staticmethod
    def assign_order(order: Order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None if no rider
            could take it (the order stays pending).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        return rider

    @staticmethod
    def assign_pending() -> list:
        """Try to assign every pending order.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        for order in list(globalvar.get_value("pending_orders", [])):
            if OrderManager.assign_order(order) is not None:
                assigned.append(order)
        return assigned

    @staticmethod
    def complete_delivery(order: Order) -> Order:
        """Finish an order, release it and credit the order fee.

        Args:
            order: The delivered order.

        Returns:
            The completed order.
        """
        tick = globalvar.get_value("tick", 0)
        order.complete(tick)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + config.ORDER_FEE)
        logger.info("order %s delivered at tick %s", order.id, tick)
        return order

    @staticmethod
    def active_orders() -> list:
        """Return all orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders", [])
                if o.status != STATUS_COMPLETED]

    @staticmethod
    def find_order(order_id: int):
        """Return the order with ``order_id``, or None."""
        for order in globalvar.get_value("orders", []):
            if order.id == order_id:
                return order
        return None
