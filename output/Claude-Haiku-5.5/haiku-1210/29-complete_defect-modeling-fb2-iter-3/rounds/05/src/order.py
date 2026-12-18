"""Order assignment and lifecycle management.

``find_best_rider_for_order`` implements the distance-first strategy: the
closest rider (by Manhattan distance to the restaurant) wins, with a penalty
per already queued order so that work is spread across riders.
"""

import logging
from typing import List, Optional, Sequence, Tuple

from globalvar import get_value
from order_model import Order
from path_planner import PathPlanner, default_planner
from rider import Rider

logger = logging.getLogger("dispatch.order")

LOAD_PENALTY = 100


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Riders already at ``max_orders_per_rider`` are skipped. The score of a
    rider is its distance to the restaurant plus ``LOAD_PENALTY`` for every
    order it already carries. Ties are broken by lower rider ID.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no rider is available.
    """
    riders = get_value("riders") or []
    max_orders = int(get_value("max_orders_per_rider", 3))
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = PathPlanner.manhattan(rider.position, order.restaurant_center)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and completes orders.

    Attributes:
        orders: Every order created during this run.
        pending: Orders waiting for a rider.
        planner: PathPlanner used to measure order distances.
    """

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create an empty order manager.

        Args:
            planner: Path planner used for distance calculations.
        """
        self.orders: List[Order] = []
        self.pending: List[Order] = []
        self._active: List[Order] = []
        self.planner = planner if planner is not None else default_planner()

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order, measure its distance and queue it for assignment.

        Args:
            res_pos: Restaurant ``(x, y)`` in 0-800.
            cus_pos: Customer ``(x, y)`` in 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        tick = get_value("current_tick", 0)
        order = Order(res_pos, cus_pos, start_time=tick)
        order.distance = self.planner.build_route(
            [order.restaurant_center, order.customer_center], speed=1).total_distance
        self.orders.append(order)
        self._active.append(order)
        self.pending.append(order)
        logger.info("order %s created: %s -> %s", order.id,
                    (order.restaurant_x, order.restaurant_y),
                    (order.customer_x, order.customer_y))
        return order

    def try_assign(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best available rider.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, Rider]]:
        """Try to assign every pending order, in creation order.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.try_assign(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned

    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been delivered."""
        return list(self._active)

    def collect_completed(self) -> List[Order]:
        """Return newly delivered orders not yet settled, and mark them settled."""
        done = []
        still_active = []
        for order in self._active:
            if order.status == "completed":
                if not order.settled:
                    order.settled = True
                    done.append(order)
            else:
                still_active.append(order)
        self._active = still_active
        return done

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id``, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
