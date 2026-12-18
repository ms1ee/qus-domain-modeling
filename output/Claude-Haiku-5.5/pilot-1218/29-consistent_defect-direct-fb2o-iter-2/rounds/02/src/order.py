"""Order assignment and dispatch.

Assignment strategy (distance first):
    1. Pick the rider with the smallest Manhattan distance to the restaurant.
    2. Break ties by choosing the rider with the fewest active orders.
    3. Break remaining ties by the lowest rider ID.

Recruitment: a rider is recruited whenever the number of pending orders is
greater than the number of idle riders and funds meet the threshold.
"""

import logging
from typing import List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Return the best rider to serve the given order.

    The choice minimizes the Manhattan distance between the rider and the
    restaurant, then the number of active orders, then the rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected rider.

    Raises:
        RuntimeError: If there are no riders in the system.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        raise RuntimeError("No riders available for assignment")
    target = order.res_pos

    def key(rider: Rider) -> Tuple[int, int, int]:
        return (PathPlanner.manhattan(rider.position, target),
                rider.active_order_count(),
                rider.rider_id)

    return min(riders, key=key)


class OrderManager:
    """Creates, assigns, and tracks orders."""

    def __init__(self, system: Optional[SystemManager] = None) -> None:
        """Create an order manager bound to a system manager.

        Args:
            system: System manager used for recruitment; a new one is created
                if omitted.
        """
        self.system = system or SystemManager()

    @property
    def orders(self) -> List[Order]:
        """All orders ever created, in creation order."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a pending order and register it.

        Args:
            res_pos: Restaurant location (x, y), each 0-1000.
            cus_pos: Customer location (x, y), each 0-1000.

        Returns:
            The created order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %d created: %s -> %s", order.id,
                    order.res_pos, order.cus_pos)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that are not yet assigned to a rider."""
        return [o for o in self.orders if o.status == "pending"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider by appending it to the rider's orders.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def process_pending(self) -> int:
        """Recruit riders if needed and assign every pending order.

        Returns:
            Number of riders recruited during this call.
        """
        recruited = self.system.recruit_if_needed(len(self.pending_orders()))
        for order in self.pending_orders():
            if not self.system.riders:
                break
            rider = find_best_rider_for_order(order)
            self.assign(order, rider)
        return recruited

    def submit_order(self, res_pos, cus_pos):
        """Create an order and dispatch it immediately.

        Args:
            res_pos: Restaurant location (x, y).
            cus_pos: Customer location (x, y).

        Returns:
            A tuple ``(order, recruited_count, rider)``. ``rider`` is None if
            the order remains pending because no rider could be assigned.
        """
        order = self.create_order(res_pos, cus_pos)
        recruited = self.process_pending()
        rider = None
        if order.rider_id is not None:
            rider = self.system.get_rider(order.rider_id)
        return order, recruited, rider
