"""Order dispatching: rider selection and order assignment.

Assignment strategy: the closest rider (Manhattan distance from the rider's
current position to the restaurant cell centre) gets the order. Load balancing
is applied as a competitive tie-breaker: riders already at maximum capacity
are only chosen when no other rider has capacity, and among equally close
riders the one with fewer orders wins.
"""

import logging
from typing import List, Optional

import globalvar
from config import DEFAULT_CONFIG
from order_model import Order
from path_planner import manhattan

LOGGER = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order):
    """Select the best rider for ``order``.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen ``Rider`` instance, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    max_load = DEFAULT_CONFIG["max_orders_per_rider"]
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_center)
        load = len(rider.orders)
        key = (load >= max_load, distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order history.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The new ``Order``.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        LOGGER.info("Order %d created", order.id)
        return order

    def assign(self, order: Order):
        """Assign ``order`` to the best rider if one is available.

        Returns:
            The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def submit(self, order: Order):
        """Assign ``order`` immediately, or queue it if no rider exists.

        Returns:
            The assigned rider, or None if the order was queued.
        """
        rider = self.assign(order)
        if rider is None:
            globalvar.get_value("pending_orders").append(order)
            LOGGER.info("Order %d queued: no riders available", order.id)
        return rider

    def assign_pending(self) -> List[Order]:
        """Try to assign every queued order.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(globalvar.get_value("pending_orders")):
            if self.assign(order) is not None:
                assigned.append(order)
        return assigned

    @staticmethod
    def pending_orders() -> List[Order]:
        """Return a copy of the queued orders."""
        return list(globalvar.get_value("pending_orders") or [])

    @staticmethod
    def all_orders() -> List[Order]:
        """Return a copy of every order created so far."""
        return list(globalvar.get_value("orders") or [])

    @staticmethod
    def active_orders() -> List[Order]:
        """Return orders that have not been completed yet."""
        return [o for o in globalvar.get_value("orders") or [] if o.status != "completed"]

    @staticmethod
    def get_order(order_id: int) -> Optional[Order]:
        """Look up an order by id."""
        for order in globalvar.get_value("orders") or []:
            if order.id == order_id:
                return order
        return None
