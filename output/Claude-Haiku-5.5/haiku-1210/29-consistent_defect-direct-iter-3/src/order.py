"""Order management: creation, rider assignment and dispatch."""

import logging
import math
from typing import Any, List, Optional, Tuple

import globalvar
from order_model import Order, validate_coordinates
from rider import Rider
from system import SystemManager

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    The rider with the fewest current (uncompleted) orders is preferred;
    ties are broken by the Euclidean distance
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders") or []
    rest_x, rest_y = order.res_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, float, int]] = None
    for rider in riders:
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (len(rider.active_orders()), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks completion."""

    def __init__(self, system: SystemManager) -> None:
        """Bind the manager to the system resource manager."""
        self._system = system

    def all_orders(self) -> List[Order]:
        """Return every order ever created."""
        return list(globalvar.get_value("orders") or [])

    def pending_orders(self) -> List[Order]:
        """Return orders that have no rider and are not completed."""
        return [o for o in self.all_orders()
                if o.rider_id is None and o.status != "completed"]

    def create_order(self, res_x: Any, res_y: Any, cus_x: Any, cus_y: Any) -> Order:
        """Validate coordinates and create a new pending order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        res_x, res_y, cus_x, cus_y = validate_coordinates([res_x, res_y, cus_x, cus_y])
        order = Order((res_x, res_y), (cus_x, cus_y))
        globalvar.get_value("orders").append(order)
        LOGGER.info("order %s created: restaurant %s customer %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign an order to the best rider, recruiting if needed.

        Returns:
            Tuple of (assigned rider or None, whether a new rider was recruited).

        Raises:
            ValueError: If the order is already assigned.
        """
        if order.rider_id is not None:
            raise ValueError(f"order {order.id} is already assigned")
        recruited = self._system.recruit_if_needed(len(self.pending_orders()))
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, recruited is not None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        LOGGER.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, recruited is not None

    def dispatch_pending(self) -> int:
        """Try to assign every pending order.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in self.pending_orders():
            rider, _ = self.assign_order(order)
            if rider is not None:
                assigned += 1
        return assigned
