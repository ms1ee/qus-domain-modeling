"""Order management: creation, assignment and completion bookkeeping."""

import logging
from typing import Any, List, Optional

import globalvar
from config import CONFIG
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger("dispatch.order")


def _list(key: str) -> list:
    """Return the list stored under ``key``, creating it if missing."""
    value = globalvar.get_value(key)
    if value is None:
        value = []
        globalvar.set_value(key, value)
    return value


def find_best_rider_for_order(order: Order) -> Any:
    """Choose the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order, so the closest rider wins
    while busy riders are de-prioritised for load balancing. Ties go to the
    lower rider ID. Riders already at ``max_orders_per_rider`` are skipped.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    cap = int(CONFIG["max_orders_per_rider"])
    penalty = int(CONFIG["load_penalty"])
    for rider in riders:
        if len(rider.orders) >= cap:
            continue
        distance = manhattan(rider.position, order.res_pos)
        key = (distance + penalty * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it globally.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        _list("orders").append(order)
        logger.info(
            "Order %d created: restaurant %s customer %s",
            order.id,
            order.raw_res_pos,
            order.raw_cus_pos,
        )
        return order

    def assign_order(self, order: Order) -> Optional[Any]:
        """Assign an order to the best rider, or queue it if none is free.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None when queued.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            pending = _list("pending_orders")
            if order not in pending:
                pending.append(order)
            logger.info("Order %d queued: no rider available.", order.id)
            return None
        self._attach(order, rider)
        return rider

    def _attach(self, order: Order, rider: Any) -> None:
        """Link an order to a rider."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = _list("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def process_pending(self) -> List[Order]:
        """Try to assign every queued order.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(_list("pending_orders")):
            rider = find_best_rider_for_order(order)
            if rider is not None:
                self._attach(order, rider)
                assigned.append(order)
        return assigned

    def pending_orders(self) -> List[Order]:
        """Return a copy of the queued orders."""
        return list(_list("pending_orders"))

    def all_orders(self) -> List[Order]:
        """Return a copy of every order created in this run."""
        return list(_list("orders"))

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in _list("orders") if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in _list("orders") if o.status == "completed"]
