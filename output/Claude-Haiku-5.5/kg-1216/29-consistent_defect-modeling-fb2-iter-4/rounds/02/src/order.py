"""Order management and rider assignment."""

import logging
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def manhattan_distance(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the best rider for an order.

    The rider with the fewest active orders is preferred; ties are broken by
    the Manhattan distance from the rider to the restaurant (closest first).

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    return min(
        riders,
        key=lambda r: (r.active_order_count(),
                       manhattan_distance(r.location, order.res_pos)),
    )


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                     tick: int = 0) -> Order:
        """Create an order and queue it as pending.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).
            tick: Creation tick.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos, start_time=tick)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %s created: %s -> %s", order.id,
                    order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that accepted the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        rider.accept_order(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def dispatch_pending(self, system) -> List[Order]:
        """Try to assign all pending orders, recruiting riders when needed.

        Args:
            system: The SystemManager used for rider recruitment.

        Returns:
            The orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self.pending):
            system.try_recruit(len(self.pending))
            if self.assign_order(order) is None:
                break
            assigned.append(order)
        return assigned

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]
