"""Order management: validation, creation, submission and assignment."""

import logging
import math
from typing import Callable, List, Optional, Sequence

import globalvar
from order_model import ORDER_PENDING, Order
from path_planner import MAP_SIZE
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class OrderValidationError(ValueError):
    """Raised when order coordinates fail validation."""


def validate_coordinates(coords: Sequence[object]) -> List[int]:
    """Validate ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Args:
        coords: Four coordinate values.

    Returns:
        List of four validated integers.

    Raises:
        OrderValidationError: If the length, type, or range is invalid.
    """
    if len(coords) != 4:
        raise OrderValidationError("An order needs exactly 4 coordinates")
    result: List[int] = []
    for value in coords:
        if isinstance(value, bool) or not isinstance(value, int):
            raise OrderValidationError(f"Coordinate {value!r} is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise OrderValidationError(f"Coordinate {value} is outside the range 0-{MAP_SIZE}")
        result.append(value)
    return result


def euclidean_distance(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``sqrt((ax - bx)^2 + (ay - by)^2)``.
    """
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the closest rider to the order's restaurant.

    Riders already carrying ``max_load`` orders are skipped, which provides
    load balancing among competing riders. Ties are broken by lower load and
    then by lower rider ID.

    Args:
        order: The order to assign.

    Returns:
        The best Rider, or None if no rider has spare capacity.
    """
    riders = globalvar.get_value("riders", []) or []
    max_load = int(globalvar.get_value("max_load", 3))
    candidates = [r for r in riders if len(r.orders) < max_load]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda r: (
            round(euclidean_distance((r.x, r.y), order.res_pos), 6),
            len(r.orders),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, stores, and assigns orders."""

    def create_order(self, coords: Sequence[object]) -> Order:
        """Validate coordinates and create a new Order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order (not yet stored or assigned).

        Raises:
            OrderValidationError: If the coordinates are invalid.
        """
        values = validate_coordinates(coords)
        return Order(values[0:2], values[2:4])

    def submit(self, order: Order) -> None:
        """Register an order in the global order list as pending.

        Args:
            order: Order to store.
        """
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("order %d submitted", order.id)

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given ID, or None.

        Args:
            order_id: Order identifier.

        Returns:
            Matching Order or None.
        """
        for order in globalvar.get_value("orders", []) or []:
            if order.id == order_id:
                return order
        return None

    def assign_pending(self, recruit: Callable[[], Optional[Rider]]) -> int:
        """Assign pending orders to riders, recruiting riders when needed.

        Recruitment triggers when the number of pending orders exceeds the
        number of idle riders and the recruiter succeeds (funds permitting).

        Args:
            recruit: Callable that recruits a new rider and returns it, or
                returns None when recruitment is not possible.

        Returns:
            Number of orders assigned during this call.
        """
        orders = globalvar.get_value("orders", []) or []
        riders = globalvar.get_value("riders", []) or []
        pending = [o for o in orders if o.status == ORDER_PENDING]
        if not pending:
            return 0

        idle = [r for r in riders if r.state == IDLE and not r.orders]
        while len(pending) > len(idle):
            new_rider = recruit()
            if new_rider is None:
                break
            idle.append(new_rider)

        assigned = 0
        for order in pending:
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            assigned += 1
            logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return assigned
