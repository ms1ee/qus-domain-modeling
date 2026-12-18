"""Order management: creation, rider assignment and completion statistics."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Tuple

import globalvar
from order_model import Order

if TYPE_CHECKING:
    from rider import Rider
    from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Find the best rider for an order using a distance-first strategy.

    The distance is the Euclidean distance between the rider's position and
    the restaurant, ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``.
    Ties are broken by the rider with fewer current orders.

    Args:
        order: The order to assign.

    Returns:
        The selected rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider: "Rider") -> Tuple[float, int, int]:
        """Build the comparison key for a rider."""
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        return distance, len(rider.active_orders()), rider.rider_id

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, dispatches and tracks orders.

    Args:
        system: The system manager used for rider recruitment.
    """

    def __init__(self, system: "SystemManager") -> None:
        self._system = system

    @property
    def orders(self) -> List[Order]:
        """All orders ever created, in creation order."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it.

        Args:
            res_pos: Restaurant coordinates.
            cus_pos: Customer coordinates.

        Returns:
            The created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("order %s created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [order for order in self.orders if order.status == "pending"]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [order for order in self.orders if order.status == "completed"]

    def dispatch(self, order: Order) -> Tuple[bool, "Rider"]:
        """Assign an order to the best rider, recruiting one if needed.

        Args:
            order: The order to dispatch.

        Returns:
            Tuple of (whether a new rider was recruited, assigned rider).

        Raises:
            RuntimeError: If no rider can be obtained.
        """
        pending = len(self.pending_orders())
        idle = self._system.idle_count()
        new_rider = self._system.maybe_recruit(pending, idle)
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available and recruitment is not possible")
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return new_rider is not None, rider
