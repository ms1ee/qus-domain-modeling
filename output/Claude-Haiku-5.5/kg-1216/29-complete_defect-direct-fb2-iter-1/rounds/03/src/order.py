"""Order assignment and lifecycle management.

Riders are chosen by a distance-first strategy with a load penalty: the
closest rider wins, but riders already carrying orders are penalized so that
work is spread across the fleet.
"""

import logging
from typing import List, Optional

import globalvar
from order_model import Order, STATUS_PENDING
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Find the best rider for an order.

    Score = Manhattan distance from the rider to the restaurant
    + LOAD_PENALTY * number of orders the rider already carries.
    Riders at capacity are excluded. Ties are broken by rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None when no rider has spare capacity.
    """
    riders: List[Rider] = globalvar.get_value("riders") or []
    candidates = [r for r in riders if len(r.orders) < MAX_ORDERS_PER_RIDER]
    if not candidates:
        return None

    def score(rider: Rider) -> tuple:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        return (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)

    return min(candidates, key=score)


class OrderManager:
    """Creates, assigns, and tracks orders."""

    def __init__(self) -> None:
        """Initialize the manager; order lists live in the global store."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])
        if globalvar.get_value("pending_orders") is None:
            globalvar.set_value("pending_orders", [])

    @staticmethod
    def _orders() -> List[Order]:
        """Return the list of all orders."""
        return globalvar.get_value("orders")

    @staticmethod
    def _pending() -> List[Order]:
        """Return the list of orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it.

        Args:
            res_pos: Restaurant (x, y) coordinates.
            cus_pos: Customer (x, y) coordinates.

        Returns:
            The new Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.on_order_added()
        logger.info("Assigned order #%d to R%d", order.id, rider.rider_id)
        return rider

    def dispatch(self, order: Order) -> Optional[Rider]:
        """Assign an order, or queue it as pending if no rider is free.

        Args:
            order: Order to dispatch.

        Returns:
            The assigned rider, or None if the order was queued.
        """
        rider = self.assign(order)
        if rider is None:
            order.status = STATUS_PENDING
            self._pending().append(order)
            logger.info("No rider available; order #%d is pending", order.id)
        return rider

    def process_pending(self) -> List[Order]:
        """Try to assign every pending order.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self._pending()):
            if self.assign(order) is not None:
                self._pending().remove(order)
                assigned.append(order)
        return assigned

    def all_orders(self) -> List[Order]:
        """Return every order created so far."""
        return list(self._orders())

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for a rider."""
        return list(self._pending())

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self._orders() if o.status == "completed"]
