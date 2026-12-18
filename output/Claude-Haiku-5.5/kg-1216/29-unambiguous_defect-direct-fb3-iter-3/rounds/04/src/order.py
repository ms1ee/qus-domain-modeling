"""Order management: creation, rider assignment and completion settlement."""

from __future__ import annotations

import logging
from typing import Optional

import config
import globalvar
from grid import manhattan
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the best rider for an order using a distance-first strategy.

    Score for each rider with spare capacity:
        manhattan(rider position, restaurant) + load_penalty * active_orders

    The lowest score wins, with the rider ID as a tie-breaker. If no rider has
    spare capacity, a new rider is recruited when funds allow. If recruitment
    is not possible, the least-loaded existing rider is used. If no riders
    exist at all, one is recruited regardless of funds.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider. The caller must append the order to its ``orders``.

    Raises:
        RuntimeError: If no rider can be obtained at all.
    """
    riders: list[Rider] = list(globalvar.get_value("riders") or [])
    capacity = int(config.PARAMS["max_orders_per_rider"])
    penalty = int(config.PARAMS["load_penalty"])
    manager = globalvar.get_value("system_manager")

    best: Optional[Rider] = None
    best_score: Optional[int] = None
    for rider in riders:
        if not rider.has_capacity(capacity):
            continue
        score = manhattan(rider.position, order.res_pos) + penalty * len(rider.orders)
        if best is None or (score, rider.rider_id) < (best_score, best.rider_id):
            best = rider
            best_score = score
    if best is not None:
        return best

    if manager is not None and manager.can_recruit():
        logger.info("No rider with spare capacity; recruiting a new rider.")
        return manager.recruit_rider()

    if riders:
        logger.warning("Funds or rider cap prevent recruitment; overloading least-loaded rider.")
        return min(
            riders,
            key=lambda r: (len(r.orders), manhattan(r.position, order.res_pos), r.rider_id),
        )

    if manager is not None:
        logger.warning("No riders exist; forcing recruitment of the first rider.")
        return manager.recruit_rider(force=True)

    raise RuntimeError("No rider available and no system manager registered")


class OrderManager:
    """Creates, dispatches and settles orders using the global store."""

    def create_order(self, res_x: int, res_y: int, cus_x: int, cus_y: int) -> Order:
        """Validate coordinates, create an order and register it.

        Args:
            res_x, res_y: Restaurant coordinates (integers, 0-800).
            cus_x, cus_y: Customer coordinates (integers, 0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        globalvar.get_value("orders").append(order)
        logger.info("Order %s created.", order.id)
        return order

    def dispatch(self, order: Order) -> tuple[Rider, bool]:
        """Assign an order to the best rider.

        The order is recorded on the rider's ``orders`` list (the rider acts
        on it during its next move).

        Args:
            order: Order to assign.

        Returns:
            A tuple ``(rider, recruited)`` where ``recruited`` is True if a new
            rider was added during this assignment.
        """
        before = len(globalvar.get_value("riders") or [])
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        after = len(globalvar.get_value("riders") or [])
        logger.info("Order %s assigned to rider %s.", order.id, rider.rider_id)
        return rider, after > before

    def active_orders(self) -> list[Order]:
        """Return all orders that have not yet been completed."""
        return [o for o in (globalvar.get_value("orders") or []) if o.status != Order.COMPLETED]

    def settle_completed(self) -> list[Order]:
        """Return newly completed orders and mark them as settled.

        Each completed order is returned exactly once so that its fee is
        credited only once.
        """
        settled: list[Order] = []
        for order in globalvar.get_value("orders") or []:
            if order.status == Order.COMPLETED and not order.settled:
                order.settled = True
                settled.append(order)
        return settled
