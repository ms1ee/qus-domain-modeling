"""Order management: creation, rider assignment and completion tracking.

Assignment strategy
-------------------
Candidate riders are those with spare order capacity. Each candidate is
scored by the Manhattan distance from its position to the restaurant plus a
load penalty per queued order; the lowest score wins (ties broken by rider
ID). This is distance-first assignment with load balancing. When no rider has
spare capacity, a new rider is recruited if funds allow.
"""

import logging
from typing import List, Optional, Sequence

import config
import globalvar
import system
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


class NoRiderAvailableError(RuntimeError):
    """Raised when no rider exists and none can be recruited."""


def _score(rider: Rider, order: Order) -> float:
    """Return the assignment score of ``rider`` for ``order`` (lower is better).

    Args:
        rider: Candidate rider.
        order: Order to be assigned.
    """
    distance = PathPlanner.manhattan(rider.position, order.res_pos)
    return distance + config.LOAD_PENALTY * len(rider.orders)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for ``order``.

    The order's ``recruited`` flag is set to True if a new rider had to be
    recruited to serve it. If no rider has spare capacity and recruitment is
    impossible, the least loaded existing rider is chosen as a fallback.

    Args:
        order: The order to assign.

    Returns:
        The selected rider (the order is not appended here).

    Raises:
        NoRiderAvailableError: If there are no riders at all and none can be
            recruited.
    """
    riders = globalvar.get_value("riders") or []
    order.recruited = False

    candidates = [r for r in riders if len(r.orders) < config.MAX_ORDERS_PER_RIDER]
    if not candidates:
        new_rider = system.recruit_rider()
        if new_rider is not None:
            order.recruited = True
            candidates = [new_rider]
    if not candidates:
        candidates = list(riders)
    if not candidates:
        raise NoRiderAvailableError(
            "no riders available and funds are insufficient to recruit one"
        )

    best = min(candidates, key=lambda r: (_score(r, order), r.rider_id))
    logger.info(
        "Order %d best rider %d (score %.1f)",
        order.id,
        best.rider_id,
        _score(best, order),
    )
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four integers in 0..800.

        Returns:
            The created order, which is also stored in the global order list.

        Raises:
            ValueError: If the input does not contain four valid coordinates.
        """
        if len(coords) != 4:
            raise ValueError("an order requires exactly four coordinates")
        order = Order(coords[0:2], coords[2:4])
        globalvar.get_value("orders").append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Rider:
        """Assign ``order`` to the best rider and return that rider.

        Args:
            order: Order to assign.

        Returns:
            The rider who received the order.
        """
        rider = find_best_rider_for_order(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def remove_order(self, order: Order) -> None:
        """Remove an order from the global list (used to roll back a failed start).

        Args:
            order: Order to remove.
        """
        orders = globalvar.get_value("orders")
        if order in orders:
            orders.remove(order)

    def active_orders(self) -> List[Order]:
        """Return all orders that have not been completed."""
        return [o for o in globalvar.get_value("orders") if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [o for o in globalvar.get_value("orders") if o.status == "completed"]

    def all_orders(self) -> List[Order]:
        """Return every order created so far."""
        return list(globalvar.get_value("orders"))

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id``, or None.

        Args:
            order_id: Identifier to look up.
        """
        for order in globalvar.get_value("orders"):
            if order.id == order_id:
                return order
        return None
