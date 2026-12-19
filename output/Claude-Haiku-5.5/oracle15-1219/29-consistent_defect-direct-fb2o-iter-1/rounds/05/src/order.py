"""Order management: validation, creation, rider assignment and estimates."""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from order_model import ACTIVE_STATUSES, Order, STATUS_PENDING
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order_manager")

INPUT_MIN = 0
INPUT_MAX = 1000
COORDINATE_COUNT = 4


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Args:
        values: Raw values (ints or integer strings).

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside 0-1000.
    """
    if len(values) != COORDINATE_COUNT:
        raise ValueError("Expected 4 integer coordinates: "
                         "restaurant_x restaurant_y customer_x customer_y")
    result: List[int] = []
    for raw in values:
        if isinstance(raw, bool):
            raise ValueError(f"'{raw}' is not an integer")
        if isinstance(raw, int):
            number = raw
        else:
            text = str(raw).strip()
            try:
                number = int(text)
            except ValueError:
                raise ValueError(f"'{raw}' is not an integer") from None
        if not INPUT_MIN <= number <= INPUT_MAX:
            raise ValueError(f"Coordinate {number} is out of range "
                             f"{INPUT_MIN}-{INPUT_MAX}")
        result.append(number)
    return result


def _active_load(rider: Any) -> int:
    """Return the number of unfinished orders held by ``rider``."""
    return sum(1 for o in rider.orders if o.status in ACTIVE_STATUSES)


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Select the rider that should receive ``order``.

    Riders with the fewest active orders are considered first. Among them the
    rider closest to the restaurant (Euclidean distance) is chosen, with rider
    ID as a final tie-breaker.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    min_load = min(_active_load(r) for r in riders)
    candidates = [r for r in riders if _active_load(r) == min_load]
    rx, ry = order.res_pos
    return min(
        candidates,
        key=lambda r: (math.hypot(r.x - rx, r.y - ry), r.rider_id),
    )


class OrderManager:
    """Creates, assigns and reports on delivery orders."""

    def create_order(self, res_x: Any, res_y: Any,
                     cus_x: Any, cus_y: Any) -> Order:
        """Validate coordinates, create a pending order and store it.

        Args:
            res_x, res_y: Restaurant coordinates (0-1000).
            cus_x, cus_y: Customer coordinates (0-1000).

        Returns:
            The newly created Order.

        Raises:
            ValueError: On invalid coordinates.
        """
        rx, ry, cx, cy = validate_coordinates([res_x, res_y, cus_x, cus_y])
        order = Order((rx, ry), (cx, cy))
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %s", order.id)
        return order

    def create_from_list(self, coords: Sequence[Any]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        return self.create_order(*validate_coordinates(list(coords)))

    def assign_order(self, order: Order) -> Optional[Any]:
        """Assign a pending order to the best rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        if order.status != STATUS_PENDING:
            return None
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        return rider

    def pending_orders(self) -> List[Order]:
        """Return all orders that still wait for a rider."""
        return [o for o in self.all_orders() if o.status == STATUS_PENDING]

    def all_orders(self) -> List[Order]:
        """Return all orders in creation order."""
        return list(globalvar.get_value("orders", []))

    def estimate(self, rider: Any, order: Order) -> Dict[str, int]:
        """Estimate distance and ticks for ``rider`` to complete ``order``.

        Args:
            rider: Candidate rider.
            order: Order to estimate.

        Returns:
            Dict with keys "distance" (units) and "ticks" (simulated ticks).
        """
        start = (rider.x, rider.y)
        stops = [order.res_pos, order.cus_pos]
        route = PathPlanner.plan_route(start, stops)
        return {
            "distance": PathPlanner.route_length(start, route),
            "ticks": PathPlanner.estimate_ticks(start, stops, rider.speed),
        }
