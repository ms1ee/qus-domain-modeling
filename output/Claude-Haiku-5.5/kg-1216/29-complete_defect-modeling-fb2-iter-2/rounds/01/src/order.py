"""Order management: rider selection, dispatch and route estimation."""

import logging
import math
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

import globalvar
from config import CONFIG
from grid import manhattan
from order_model import (STATUS_COMPLETED, Order)
from path_planner import PathPlanner

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order``.

    The strategy is distance-first: the score of a rider is its Manhattan
    distance to the restaurant plus a load penalty for every order already
    queued on that rider. The lowest score wins; ties go to the lower rider
    id. This gives closest-rider-first assignment with load balancing.

    Args:
        order: The order to be dispatched.

    Returns:
        The chosen :class:`Rider`, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key: Optional[Tuple[float, int]] = None
    penalty = CONFIG["load_penalty"]
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, dispatches and tracks orders.

    Attributes:
        orders: Every order ever created (history).
        pending: Orders waiting for a rider to be recruited.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, restaurant: Any, customer: Any) -> Order:
        """Create and register a new order.

        Args:
            restaurant: ``(x, y)`` of the restaurant (0-800).
            customer: ``(x, y)`` of the customer (0-800).

        Returns:
            The new :class:`Order`.
        """
        order = Order(restaurant, customer)
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def dispatch(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider, or queue it if none exists.

        Args:
            order: Order to dispatch.

        Returns:
            The rider that received the order, or None if it is pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            logger.info("Order %d pending: no rider available", order.id)
            return None
        if order in self.pending:
            self.pending.remove(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def dispatch_pending(self) -> None:
        """Try to dispatch every pending order in arrival order."""
        for order in list(self.pending):
            self.dispatch(order)

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed yet."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    @staticmethod
    def estimate_route(rider: "Rider", order: Order) -> Tuple[List[Tuple[int, int]], float, int]:
        """Estimate the route of ``order`` from the rider's position.

        The route consists of the leg to the restaurant followed by the leg
        to the customer (a single continuous path).

        Args:
            rider: The rider that will execute the order.
            order: The order to plan.

        Returns:
            Tuple ``(points, distance, ticks)`` where ``points`` are the
            waypoints after the rider's current position, ``distance`` is the
            total route length and ``ticks`` the estimated travel time.
        """
        planner = PathPlanner()
        start = (rider.x, rider.y)
        leg_one = planner.plan(start, order.res_pos)
        middle = leg_one[-1] if leg_one else start
        leg_two = planner.plan(middle, order.cus_pos)
        points = leg_one + leg_two
        distance = planner.route_length(start, points)
        ticks = int(math.ceil(distance / max(rider.speed, 1)))
        return points, distance, ticks
