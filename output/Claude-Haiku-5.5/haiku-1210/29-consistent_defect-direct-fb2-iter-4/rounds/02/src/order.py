"""Order creation, rider assignment and dispatch of pending orders."""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import STATUS_PENDING, Order

logger = logging.getLogger(__name__)


def euclidean_distance(a: Sequence[int], b: Sequence[int]) -> float:
    """Return sqrt((ax - bx)^2 + (ay - by)^2).

    Args:
        a: First point.
        b: Second point.
    """
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order: Order):
    """Select the rider that should receive an order.

    Strategy (distance-first):
        1. Smallest distance from the rider to the restaurant.
        2. Fewest currently active orders.
        3. Lowest rider ID (deterministic tie-break).

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders", [])
    best = None
    best_key = None
    for rider in riders:
        key = (
            euclidean_distance((rider.x, rider.y), order.res_pos),
            len(rider.active_orders()),
            rider.rider_id,
        )
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks their status."""

    def __init__(self, system) -> None:
        """Bind the manager to the system manager.

        Args:
            system: The SystemManager instance providing funds and recruitment.
        """
        self.system = system

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created so far."""
        return globalvar.get_value("orders", [])

    def pending_orders(self) -> List[Order]:
        """Return orders still waiting for a rider."""
        return [o for o in self.all_orders() if o.status == STATUS_PENDING]

    def create_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Order:
        """Create a pending order from user-supplied coordinates.

        Args:
            res_x: Restaurant X coordinate.
            res_y: Restaurant Y coordinate.
            cus_x: Customer X coordinate.
            cus_y: Customer Y coordinate.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        self.all_orders().append(order)
        logger.info("Order %s created", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[object]:
        """Assign an order to the best rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def dispatch_pending(self) -> list:
        """Recruit as needed and assign every pending order in FIFO order.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assigned = []
        for order in list(self.pending_orders()):
            self.system.maybe_recruit(len(self.pending_orders()))
            rider = self.assign_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned
