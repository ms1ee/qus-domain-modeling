"""Order management: creation, validation, rider selection and dispatch."""

import logging
from typing import List, Optional, Sequence, Tuple

from globalvar import get_value
from order_model import Order
from path_planner import MAP_SIZE, manhattan
from rider import IDLE, Rider
from system import SystemManager

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 100  # distance-equivalent penalty per already-assigned order


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The primary criterion is the Manhattan distance from the rider to the
    restaurant. A load penalty per already-assigned order balances work
    across riders. Riders at their order limit are excluded.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None when no rider is eligible.
    """
    best: Optional[Rider] = None
    best_score: Optional[Tuple[int, int]] = None
    for rider in get_value("riders", []):
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_score is None or score < best_score:
            best, best_score = rider, score
    return best


class OrderManager:
    """Creates, validates, assigns and tracks orders."""

    def __init__(self, system: Optional[SystemManager] = None) -> None:
        """Create the manager.

        Args:
            system: SystemManager used for recruitment; created if omitted.
        """
        self.system = system or SystemManager()

    @staticmethod
    def validate_coordinates(coords: Optional[Sequence[int]]) -> List[int]:
        """Validate the four order coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The validated list of integers.

        Raises:
            ValueError: On wrong length, wrong type, or out-of-range values.
        """
        if coords is None or len(coords) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        result: List[int] = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("coordinates must be integers")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
            result.append(value)
        return result

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from user coordinates and register it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The new Order.
        """
        rx, ry, cx, cy = self.validate_coordinates(coords)
        order = Order((rx, ry), (cx, cy))
        get_value("orders", []).append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to a rider, recruiting one when necessary.

        A new rider is recruited when no rider is idle and recruitment is
        affordable. Otherwise the best existing rider is chosen.

        Args:
            order: Order to assign.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            RuntimeError: If no rider can serve the order.
        """
        riders = get_value("riders", [])
        has_idle = any(r.state == IDLE and not r.orders for r in riders)
        if not has_idle and self.system.can_recruit():
            new_rider = self.system.recruit_rider()
            new_rider.orders.append(order)
            order.assign_to(new_rider.rider_id)
            logger.info("Order %d assigned to new rider %d", order.id, new_rider.rider_id)
            return new_rider, True

        rider = find_best_rider_for_order(order)
        if rider is None:
            if self.system.can_recruit():
                new_rider = self.system.recruit_rider()
                new_rider.orders.append(order)
                order.assign_to(new_rider.rider_id)
                return new_rider, True
            raise RuntimeError("no rider is available and funds are insufficient to recruit")

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, False
