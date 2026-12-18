"""Order management: creation, rider assignment and route simulation."""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order, validate_coordinate
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def _latest_riders() -> List[Rider]:
    """Return one rider per ID, keeping the most recently registered one."""
    riders = globalvar.get_value("riders") or []
    latest: Dict[int, Rider] = {}
    for rider in riders:
        latest[rider.rider_id] = rider
    return list(latest.values())


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Return the rider closest to the order's restaurant.

    Distance is Euclidean: ``sqrt((rx - res_x)^2 + (ry - res_y)^2)``.
    Ties are broken by lower current load, then by lower rider ID, which
    balances the workload among equally placed riders. Only the most
    recently registered rider for each ID is considered.

    Args:
        order: The order to be assigned.

    Returns:
        The best rider, or None if no riders exist.
    """
    riders = _latest_riders()
    if not riders:
        return None
    res_x, res_y = order.res_pos
    return min(
        riders,
        key=lambda r: (math.hypot(r.x - res_x, r.y - res_y),
                       len(r.orders), r.rider_id),
    )


class OrderManager:
    """Create, dispatch and simulate orders."""

    def __init__(self, system: SystemManager) -> None:
        """Bind the manager to the system state.

        Args:
            system: The system manager used for recruitment and ticks.
        """
        self.system = system

    @staticmethod
    def all_orders() -> List[Order]:
        """Return the list of all orders ever created."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def pending_orders(self) -> List[Order]:
        """Return orders not yet assigned to any rider."""
        return [o for o in self.all_orders()
                if o.rider_id is None and o.status != "completed"]

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned and not yet completed."""
        return [o for o in self.all_orders() if o.status != "completed"]

    def create_order(self, coords: Sequence[int]) -> Order:
        """Validate ``[restaurant_x, restaurant_y, customer_x, customer_y]``
        and create a pending order.

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        if len(coords) != 4:
            raise ValueError("An order requires exactly 4 coordinates")
        values = [validate_coordinate(v) for v in coords]
        order = Order((values[0], values[1]), (values[2], values[3]))
        self.all_orders().append(order)
        logger.info("Created order %s", order.id)
        return order

    def dispatch(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Recruit if needed and assign the order to the closest rider.

        Returns:
            A tuple ``(rider, new_rider_added)``. ``rider`` is None when no
            rider could be found.
        """
        recruited = self.system.recruit_if_needed(len(self.pending_orders()))
        new_rider = recruited is not None
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, new_rider
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, new_rider

    def _simulate_until_complete(self, order: Order, rider: Rider) -> List[Tuple[int, int]]:
        """Advance the system tick by tick until ``order`` is completed.

        Returns:
            The rider's positions, starting with the position before the
            first tick.

        Raises:
            RuntimeError: If the order does not finish within the tick limit.
        """
        limit = int(self.system.get_param("max_order_ticks"))
        route = [rider.position]
        for _ in range(limit):
            self.system.tick()
            route.append(rider.position)
            if order.status == "completed":
                return route
        raise RuntimeError(f"Order {order.id} did not complete within {limit} ticks")

    def process_order(self, coords: Sequence[int]) -> Dict[str, Any]:
        """Create, dispatch and fully execute an order.

        Returns:
            A dictionary with the keys ``order_id``, ``restaurant``,
            ``customer``, ``new_rider``, ``rider_id``, ``speed``, ``time``,
            ``distance``, ``route`` and ``order``.

        Raises:
            RuntimeError: If no rider is available or simulation fails.
        """
        order = self.create_order(coords)
        rider, new_rider = self.dispatch(order)
        if rider is None:
            raise RuntimeError("No rider available; the order remains pending")
        route = self._simulate_until_complete(order, rider)
        return {
            "order": order,
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "time": order.time_taken,
            "distance": order.distance,
            "route": route,
        }
