"""Order management and rider assignment logic."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the rider that should receive ``order``.

    Strategy: the rider with the fewest current active orders wins; ties are
    broken by the Euclidean distance from the rider to the restaurant,
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None

    def key(rider: Rider) -> Tuple[int, float]:
        load = len(rider.active_orders())
        distance = math.sqrt(
            (rider.x - order.restaurant_x) ** 2 + (rider.y - order.restaurant_y) ** 2
        )
        return load, distance

    return min(riders, key=key)


class OrderManager:
    """Creates, assigns and completes orders.

    Attributes:
        pending_orders: Orders waiting for a rider.
        completed_orders: Delivered orders, in completion order.
        all_orders: Every order created during this run.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.pending_orders: List[Order] = []
        self.completed_orders: List[Order] = []
        self.all_orders: List[Order] = []
        self._recorded_ids = set()

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order and add it to the pending queue.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.pending_orders.append(order)
        self.all_orders.append(order)
        logger.debug("Created order %s", order.id)
        return order

    def assign_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign every pending order to its best available rider.

        Returns:
            List of (order, rider) pairs that were assigned.
        """
        assignments: List[Tuple[Order, Rider]] = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            self.pending_orders.remove(order)
            assignments.append((order, rider))
            logger.debug("Order %s assigned to rider %s", order.id, rider.rider_id)
        return assignments

    def collect_completed(self) -> None:
        """Move newly delivered orders into ``completed_orders`` exactly once."""
        for rider in globalvar.get_value("riders", []) or []:
            for order in rider.orders:
                if order.status == "completed" and order.id not in self._recorded_ids:
                    self._recorded_ids.add(order.id)
                    self.completed_orders.append(order)
