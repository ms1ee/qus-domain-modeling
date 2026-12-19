"""Order management: creation, rider selection and dispatching."""

from __future__ import annotations

import logging
import math
from typing import List, Optional

import globalvar
from order_model import STATUS_PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the best rider for ``order``.

    Selection rules:
        1. The rider with the fewest active orders is preferred.
        2. Ties are broken by the Euclidean distance
           sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", [])
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        load = rider.active_order_count()
        distance = math.sqrt((rider.x - order.restaurant_x) ** 2
                             + (rider.y - order.restaurant_y) ** 2)
        key = (load, distance)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, dispatches and tracks orders.

    Attributes:
        system: The SystemManager used for recruitment decisions.
    """

    def __init__(self, system) -> None:
        """Create an order manager bound to a system manager.

        Args:
            system: SystemManager instance.
        """
        self.system = system

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order history.

        Args:
            res_pos: Restaurant (x, y) in map units.
            cus_pos: Customer (x, y) in map units.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("order %d created", order.id)
        return order

    def dispatch(self, order: Order) -> Optional[Rider]:
        """Assign a pending order to the best rider, recruiting if needed.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or None if the order could
            not be assigned (it remains pending).
        """
        if order.status != STATUS_PENDING:
            return None
        self.system.ensure_capacity()
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("no rider available for order %d", order.id)
            return None
        rider.assign_order(order)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def pending_orders(self) -> List[Order]:
        """Return all orders still waiting for assignment."""
        return [order for order in globalvar.get_value("orders")
                if order.status == STATUS_PENDING]

    def all_orders(self) -> List[Order]:
        """Return the complete order history."""
        return list(globalvar.get_value("orders"))

    def retry_pending(self) -> int:
        """Try to dispatch every pending order.

        Returns:
            The number of orders successfully assigned.
        """
        assigned = 0
        for order in self.pending_orders():
            if self.dispatch(order) is not None:
                assigned += 1
        return assigned
