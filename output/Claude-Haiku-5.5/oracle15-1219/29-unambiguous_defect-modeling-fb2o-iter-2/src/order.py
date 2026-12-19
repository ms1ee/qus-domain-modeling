"""Order creation, best-rider selection and assignment."""

from __future__ import annotations

import logging
from typing import List, Optional

import config
import globalvar
import system
from order_model import Order, STATUS_REJECTED
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    Each rider below the per-rider order limit is scored by the distance
    from its planned position to the restaurant plus a load penalty per
    active order. The lowest score wins, which balances distance and load.
    If no rider qualifies, a new rider is recruited when funds allow.

    Args:
        order: The order to dispatch.

    Returns:
        The chosen :class:`Rider`, or None if no rider can be obtained.
    """
    riders = globalvar.get_value("riders", []) or []
    max_load = int(config.SETTINGS["max_orders_per_rider"])
    penalty = int(config.SETTINGS["load_penalty"])

    best: Optional[Rider] = None
    best_score: Optional[int] = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        score = rider.plan_position.manhattan(order.res_pos) + penalty * load
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best, best_score = rider, score

    if best is None:
        best = system.recruit_rider()
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    @property
    def orders(self) -> List[Order]:
        """All orders created in this session."""
        return globalvar.get_value("orders", [])

    def create_order(self, restaurant, customer) -> Order:
        """Create an order and store it in the history.

        Args:
            restaurant: ``[x, y]`` restaurant coordinates (0-800).
            customer: ``[x, y]`` customer coordinates (0-800).

        Returns:
            The new :class:`Order`.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(restaurant, customer)
        self.orders.append(order)
        logger.info("order %d created", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider and charge the operating cost.

        Args:
            order: An order created by :meth:`create_order`.

        Returns:
            The rider that accepted the order, or None if the order was
            rejected because no rider was available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = STATUS_REJECTED
            logger.warning("order %d rejected: no rider available", order.id)
            return None

        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.sync_orders()
        funds = int(globalvar.get_value("funds", 0) or 0)
        globalvar.set_value(
            "funds", funds - int(config.SETTINGS["operational_cost_per_order"])
        )
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider
