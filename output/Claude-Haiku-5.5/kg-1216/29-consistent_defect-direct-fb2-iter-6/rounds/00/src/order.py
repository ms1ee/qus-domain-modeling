"""Order management: rider assignment and order bookkeeping."""

from __future__ import annotations

import logging
import math
from typing import Any

import globalvar
from order_model import Order
from system import SystemManager

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Any:
    """Choose the best rider for ``order``.

    Strategy (distance-first): the rider nearest to the restaurant by
    Euclidean distance ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``
    is selected. Ties are broken by the fewest active orders, then by rider ID.

    Args:
        order: The order to assign.

    Returns:
        The chosen ``Rider``.

    Raises:
        LookupError: If no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        raise LookupError("No riders are available for assignment.")
    rest_x, rest_y = order.res_pos

    def sort_key(rider: Any) -> tuple[float, int, int]:
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        return (round(distance, 6), len(rider.active_orders()), rider.rider_id)

    return min(riders, key=sort_key)


def estimate_ticks(rider: Any, order: Order) -> int:
    """Estimate ticks until ``order`` is delivered by ``rider``.

    The estimate walks the rider's queue of active orders in order, summing
    Manhattan distances (equal to street path length) and dividing by speed.
    It is an approximation because it ignores progress already made.

    Args:
        rider: Rider the order is assigned to (order already appended).
        order: The order to estimate.

    Returns:
        Estimated number of ticks (rounded up).
    """
    total = 0
    current = (rider.x, rider.y)
    for queued in rider.active_orders():
        for stop in (queued.res_pos, queued.cus_pos):
            total += abs(current[0] - stop[0]) + abs(current[1] - stop[1])
            current = stop
        if queued is order:
            break
    return math.ceil(total / max(1, rider.speed))


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        system: The ``SystemManager`` used for recruitment decisions.
    """

    def __init__(self, system_manager: SystemManager | None = None) -> None:
        """Create the manager.

        Args:
            system_manager: Optional existing system manager.
        """
        self.system = system_manager or SystemManager()

    @property
    def all_orders(self) -> list[Order]:
        """Every order created so far (including completed ones)."""
        return list(globalvar.get_value("orders") or [])

    def active_orders(self) -> list[Order]:
        """Orders that have not yet been completed."""
        return [o for o in self.all_orders if o.status != "completed"]

    def create_order(
        self, restaurant_pos: Any, customer_pos: Any
    ) -> tuple[Order, Any, bool]:
        """Create an order, recruit a rider if needed and assign it.

        Recruitment happens when the number of pending (active) orders exceeds
        the number of idle riders and funds allow it.

        Args:
            restaurant_pos: Restaurant ``(x, y)``.
            customer_pos: Customer ``(x, y)``.

        Returns:
            Tuple ``(order, rider, new_rider_added)``.

        Raises:
            ValueError: For invalid coordinates.
            RuntimeError: If no rider exists and recruitment is impossible.
        """
        order = Order(restaurant_pos, customer_pos)
        pending = len(self.active_orders()) + 1
        new_rider = self.system.maybe_recruit(pending)
        if not self.system.riders:
            raise RuntimeError(
                "No rider is available and funds are insufficient to recruit one."
            )
        rider = find_best_rider_for_order(order)
        self.assign(order, rider)
        orders = globalvar.get_value("orders")
        orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return order, rider, new_rider is not None

    def assign(self, order: Order, rider: Any) -> None:
        """Assign ``order`` to ``rider``.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
