"""Order creation, distance-first rider assignment and order bookkeeping."""

import logging
from typing import TYPE_CHECKING, List, Sequence, Tuple

import globalvar
from order_model import Order
from path_planner import MAP_SIZE, PathPlanner

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider
    from system import SystemManager

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = MAP_SIZE


def validate_order_coordinates(values: Sequence[object]) -> List[int]:
    """Validate the four order coordinates.

    Args:
        values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        list[int]: The validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value lies outside 0-800.
    """
    items = list(values)
    if len(items) != 4:
        raise ValueError(
            "an order needs exactly 4 coordinates: restaurant_x restaurant_y "
            "customer_x customer_y"
        )
    result: List[int] = []
    for value in items:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}"
            )
        result.append(value)
    return result


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the most suitable rider for an order (distance-first).

    The score is the street distance from the rider to the restaurant plus a
    load penalty per already-held order, which balances load across riders.
    Riders already holding the maximum number of orders are skipped. Ties are
    broken by lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        Rider: The chosen rider, or None if no rider can accept the order.
    """
    riders = globalvar.get_value("riders", []) or []
    max_orders = int(globalvar.get_value("max_orders_per_rider", 3))
    penalty = int(globalvar.get_value("load_penalty", 150))
    best = None
    best_key: Tuple[int, int] = (0, 0)
    for rider in riders:
        load = len(rider.orders)
        if load >= max_orders:
            continue
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        key = (distance + penalty * load, rider.rider_id)
        if best is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Create orders, assign them to riders and track active orders."""

    def __init__(self, system: "SystemManager") -> None:
        """Bind the manager to the system resource manager.

        Args:
            system: The SystemManager used for recruitment decisions.
        """
        self.system = system

    def create_order(self, coords: Sequence[object]) -> Order:
        """Validate coordinates and create an (unassigned) order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Order: The new order with snapped coordinates.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        restaurant_x, restaurant_y, customer_x, customer_y = validate_order_coordinates(coords)
        return Order((restaurant_x, restaurant_y), (customer_x, customer_y))

    def assign_order(self, order: Order) -> Tuple["Rider", bool]:
        """Assign an order to the best rider, recruiting one if needed.

        Args:
            order: The order to assign.

        Returns:
            tuple[Rider, bool]: The assigned rider and whether a new rider
            was recruited for this order.

        Raises:
            RuntimeError: If no rider can take the order.
        """
        new_rider = False
        if self.system.needs_recruit():
            if self.system.recruit_rider() is not None:
                new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider is available to take this order")
        active = globalvar.get_value("orders")
        if not isinstance(active, list):
            active = []
            globalvar.set_value("orders", active)
        active.append(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d.", order.id, rider.rider_id)
        return rider, new_rider

    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been delivered.

        Returns:
            list[Order]: Active orders.
        """
        return list(globalvar.get_value("orders", []) or [])

    def all_orders(self) -> List[Order]:
        """Return historic (completed) orders followed by active orders.

        Returns:
            list[Order]: All known orders.
        """
        history = list(globalvar.get_value("order_history", []) or [])
        return history + self.active_orders()
