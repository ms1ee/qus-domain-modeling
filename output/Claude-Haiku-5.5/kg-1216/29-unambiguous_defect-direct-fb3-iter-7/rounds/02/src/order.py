"""Order management: creation, rider assignment and route planning.

The assignment strategy chooses the rider that minimises
``distance_to_restaurant + LOAD_PENALTY * queued_orders`` among riders that
still have capacity.  If no rider is idle and funds allow, a new rider is
recruited first.
"""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import STEP, PathPlanner, Point, manhattan
from rider import DELIVERING, Rider
from system import SystemManager

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 100   # distance units added per already-queued order

logger = logging.getLogger(__name__)


def _riders() -> List[Rider]:
    """Return the shared rider list, creating it if necessary."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


def _orders() -> List[Order]:
    """Return the shared order list, creating it if necessary."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for ``order``.

    Recruits a new rider first when no rider is idle and the system can
    afford one.  Among riders with spare capacity, the one with the lowest
    cost (path distance to the restaurant plus a load penalty) wins; ties go
    to the lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected :class:`Rider`, or None if no rider can take the order.
    """
    planner = PathPlanner()
    system = SystemManager()
    riders = _riders()
    if not any(len(r.orders) == 0 for r in riders) and system.can_recruit():
        system.recruit_rider()
        riders = _riders()

    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = planner.path_length(rider.position, order.res_pos)
        if distance is None:
            distance = manhattan(rider.position, order.res_pos)
        cost = distance + LOAD_PENALTY * len(rider.orders)
        key = (cost, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and plans routes for orders."""

    def __init__(self) -> None:
        """Create the manager with its own path planner."""
        self._planner = PathPlanner()

    def create_order(self, restaurant: Point, customer: Point) -> Order:
        """Validate coordinates, create an order and store it.

        Args:
            restaurant: ``(x, y)`` restaurant location (0-800).
            customer: ``(x, y)`` customer location (0-800).

        Returns:
            The newly created :class:`Order`.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(restaurant, customer)
        _orders().append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign ``order`` to the best rider.

        Returns:
            A tuple ``(rider, new_rider_recruited)``.  ``rider`` is None if
            the order stays pending.
        """
        before = len(_riders())
        rider = find_best_rider_for_order(order)
        new_rider = len(_riders()) > before
        if rider is None:
            order.status = "pending"
            logger.warning("No rider available for order %d", order.id)
            return None, new_rider
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider

    def plan_route(self, rider: Rider) -> Tuple[List[Point], int]:
        """Plan a multi-destination route covering all of a rider's orders.

        Legs are chained: rider position -> restaurant -> customer -> next
        restaurant, and so on.  If the rider is already delivering its first
        order, that order's restaurant leg is skipped.

        Returns:
            A tuple ``(points, ticks)``: the connected lattice path and the
            estimated number of ticks needed at the rider's speed.
        """
        stops: List[Point] = []
        for index, order in enumerate(rider.orders):
            if index == 0 and rider.state == DELIVERING:
                stops.append(order.cus_pos)
            else:
                stops.extend([order.res_pos, order.cus_pos])

        current = rider.position
        full: List[Point] = [current]
        for stop in stops:
            leg = self._planner.find_path(current, stop)
            if not leg:
                logger.warning("Unreachable stop %s for rider %d",
                               stop, rider.rider_id)
                continue
            full.extend(leg[1:])
            current = stop

        units = (len(full) - 1) * STEP
        ticks = math.ceil(units / rider.speed) if rider.speed > 0 else 0
        return full, ticks

    def list_orders(self) -> List[Order]:
        """Return all orders created in this session."""
        return _orders()

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in _orders():
            if order.id == order_id:
                return order
        return None
