"""Order lifecycle management: creation, rider selection and dispatch."""

import logging
import math
from typing import Optional, Tuple

import globalvar
from order_model import Order
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the rider that should receive ``order``.

    Strategy: the assignment always goes to a rider with the fewest current
    (non-completed) orders; among those, the closest rider to the restaurant
    is chosen using the Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: The order to be assigned.

    Returns:
        The selected ``Rider``.

    Raises:
        ValueError: If no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        raise ValueError("no riders available")
    min_load = min(len(r.active_orders()) for r in riders)
    candidates = [r for r in riders if len(r.active_orders()) == min_load]

    def distance(rider: Rider) -> float:
        return math.sqrt((rider.x - order.res_pos[0]) ** 2
                         + (rider.y - order.res_pos[1]) ** 2)

    return min(candidates, key=distance)


class OrderManager:
    """Creates, assigns and tracks orders for a ``SystemManager``."""

    def __init__(self, system: SystemManager) -> None:
        """Bind the manager to the system state.

        Args:
            system: The owning ``SystemManager``.
        """
        self._system = system

    def create_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Order:
        """Create an order from raw coordinates and register it.

        Args:
            res_x: Restaurant x coordinate (0-800).
            res_y: Restaurant y coordinate (0-800).
            cus_x: Customer x coordinate (0-800).
            cus_y: Customer y coordinate (0-800).

        Returns:
            The created ``Order`` (status ``pending``).
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        self._system.orders.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign an order, recruiting a rider first when the rule allows.

        Args:
            order: A pending order.

        Returns:
            Tuple ``(rider, recruited)``. ``rider`` is None when no rider is
            available (the order stays pending). ``recruited`` is True when a
            new rider was created for this assignment.
        """
        new_rider = self._system.maybe_recruit(self._system.pending_order_count())
        if not self._system.riders:
            return None, False
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to R%d", order.id, rider.rider_id)
        return rider, new_rider is not None

    def dispatch_pending(self) -> int:
        """Try to assign every pending order, oldest first.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        pending = [o for o in self._system.orders if o.status == "pending"]
        for order in pending:
            rider, _ = self.assign_order(order)
            if rider is None:
                break
            assigned += 1
        return assigned


def dispatch_pending_orders(system: SystemManager) -> int:
    """Module-level helper used by the simulation tick loop."""
    return OrderManager(system).dispatch_pending()
