"""Order creation, rider assignment and order bookkeeping.

``find_best_rider_for_order`` implements the distance-first dispatch rule:
the idle rider nearest to the restaurant wins, with a load penalty applied to
busy riders so that work is balanced. When no rider is idle and the system can
afford a new one, a rider is recruited automatically.
"""

import logging
from typing import Any, List, Optional, Tuple

import config
import globalvar
import system
from order_model import ASSIGNED, COMPLETED, UNASSIGNED, Order
from path_planner import GRID_SIZE, PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def _settings() -> dict:
    """Return the active settings, falling back to the defaults."""
    return globalvar.get_value("settings") or config.DEFAULT_SETTINGS


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Rules:
        1. If no rider is idle and a new rider is affordable, recruit one.
        2. Otherwise choose the rider minimising
           ``distance(rider, restaurant) + load_penalty * active_orders``.
        3. Ties are broken by the smaller rider id.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None when no rider exists and none can be
        recruited.
    """
    riders: List[Rider] = globalvar.get_value("riders", [])
    manager = globalvar.get_value("system")
    idle = [r for r in riders if r.state == IDLE and not r.orders]
    if not idle and manager is not None:
        recruited = manager.recruit_rider()
        if recruited is not None:
            return recruited
    if not riders:
        return None
    penalty = int(_settings()["load_penalty"])

    def score(rider: Rider) -> Tuple[int, int]:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        return distance + penalty * len(rider.orders), rider.rider_id

    return min(riders, key=score)


class OrderManager:
    """Creates, dispatches and tracks delivery orders.

    Attributes:
        order_count: Number of orders created in this session.
    """

    def __init__(self) -> None:
        """Create an order manager with no orders created yet."""
        self.order_count = 0

    def create_order(self, coords: List[int]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Coordinates are validated to lie in 0-800 and then snapped to the
        nearest grid location (multiples of 100).

        Args:
            coords: Four integer coordinates.

        Returns:
            The newly created Order, which is also stored globally.

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        if len(coords) != 4:
            raise ValueError("An order needs exactly 4 coordinates.")
        values = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"Coordinate {value!r} is not an integer.")
            if not 0 <= value <= GRID_SIZE:
                raise ValueError(
                    f"Coordinate {value} is outside the range 0-{GRID_SIZE}.")
            values.append(value)
        restaurant = PathPlanner.snap_point(values[0], values[1])
        customer = PathPlanner.snap_point(values[2], values[3])
        order = Order(restaurant, customer)
        globalvar.get_value("orders").append(order)
        self.order_count += 1
        logger.info("Created order %d", order.id)
        return order

    def dispatch_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Assign an order to the best rider.

        Args:
            order: Order to dispatch.

        Returns:
            Tuple ``(rider, new_rider)``; rider is None when no rider could be
            assigned, and new_rider is True when a rider was recruited.
        """
        riders = globalvar.get_value("riders", [])
        before = len(riders)
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = UNASSIGNED
            logger.warning("No rider available for order %d", order.id)
            return None, False
        new_rider = len(globalvar.get_value("riders", [])) > before
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    @staticmethod
    def completed_orders() -> List[Order]:
        """Return all completed orders."""
        return [o for o in globalvar.get_value("orders", [])
                if o.status == COMPLETED]

    @staticmethod
    def active_orders() -> List[Order]:
        """Return orders that are assigned and not yet completed."""
        return [o for o in globalvar.get_value("orders", [])
                if o.status == ASSIGNED or o.is_active()]
