"""Order assignment: best-rider selection and order lifecycle orchestration."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from input_manager import InputError
from order_model import STATUS_PENDING, Order
from path_planner import ROAD_STEP, PathPlanner, manhattan
from rider import Rider

logger = logging.getLogger("dispatch.order")

LOAD_PENALTY = 150
MAX_ORDERS_PER_RIDER = 3


def validate_coordinates(coords) -> List[int]:
    """Validate the four order coordinates.

    Args:
        coords: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        The validated list of integers.

    Raises:
        InputError: If the count, type or range is invalid.
    """
    values = list(coords)
    if len(values) != 4:
        raise InputError("an order needs exactly four coordinates")
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise InputError("coordinates must be integers")
        if not 0 <= value <= 800:
            raise InputError(f"coordinate {value} is outside the 0-800 range")
    return values


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for ``order``.

    The score is the Manhattan distance from the rider's current position to
    the restaurant plus a load penalty for each order already held. The
    lowest score wins; ties are broken by rider ID. Riders already holding
    MAX_ORDERS_PER_RIDER orders are not eligible.

    Args:
        order: The order to be assigned.

    Returns:
        The best Rider, or None if no eligible rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    origin = order.res_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), origin)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Create, assign and queue orders using the system manager."""

    def __init__(self, system):
        """Create the manager.

        Args:
            system: The SystemManager used for recruitment decisions.
        """
        self.system = system

    def create_order(self, coords) -> Order:
        """Validate coordinates and register a new order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order (status ``pending`` until dispatched).
        """
        values = validate_coordinates(coords)
        order = Order((values[0], values[1]), (values[2], values[3]))
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %s restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def _has_idle_rider(self) -> bool:
        """Return True if some rider has no assigned orders."""
        return any(not r.orders for r in (globalvar.get_value("riders", []) or []))

    def dispatch(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign ``order`` to the best rider, recruiting if necessary.

        A new rider is recruited only when no rider is idle and the best
        candidate is busy (or none is eligible), funds allow it, and the
        maximum rider count has not been reached.

        Args:
            order: The order to dispatch.

        Returns:
            A tuple ``(rider, new_rider_added)``. ``rider`` is None when the
            order stays pending.
        """
        new_added = False
        best = find_best_rider_for_order(order)
        if (not self._has_idle_rider()
                and (best is None or best.orders)
                and self.system.can_recruit()):
            recruit = self.system.recruit_rider()
            if recruit is not None:
                new_added = True
                best = find_best_rider_for_order(order) or best or recruit
        if best is None:
            order.status = STATUS_PENDING
            logger.info("Order %s pending: no rider available", order.id)
            return None, new_added
        order.assign_to(best.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, best.rider_id)
        return best, new_added

    def dispatch_pending(self) -> int:
        """Try to dispatch every pending order.

        Returns:
            The number of orders that were assigned.
        """
        assigned = 0
        for order in list(globalvar.get_value("orders", []) or []):
            if order.status == STATUS_PENDING:
                rider, _ = self.dispatch(order)
                if rider is not None:
                    assigned += 1
        return assigned

    @staticmethod
    def estimate_route(rider: Rider, order: Order) -> List[Tuple[int, int]]:
        """Return the planned waypoints: rider -> restaurant -> customer.

        The estimate starts from the rider's current position and ignores
        any orders already queued on the rider.
        """
        first = PathPlanner.plan_route((rider.x, rider.y), order.res_pos) or []
        second = PathPlanner.plan_route(order.res_pos, order.cus_pos) or []
        return list(first) + list(second)

    @staticmethod
    def estimate_eta(rider: Rider, route: List[Tuple[int, int]]) -> int:
        """Return the estimated number of ticks needed to traverse ``route``."""
        if not route:
            return 0
        steps = max(1, rider.speed // ROAD_STEP)
        return math.ceil(len(route) / steps)
