"""Order management: validation, rider assignment and order bookkeeping."""

import logging
from typing import TYPE_CHECKING, Any, List, Optional, Sequence

import config
import globalvar
from order_model import STATUS_CANCELLED, Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate an order coordinate list.

    Args:
        values: Expected to contain exactly four integers
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        The coordinates as a list of ints.

    Raises:
        ValueError: If the count, type or range is invalid.
    """
    if len(values) != 4:
        raise ValueError("Exactly 4 coordinates are required.")
    result: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer.")
        if not config.MIN_COORD <= value <= config.MAX_COORD:
            raise ValueError(
                f"Coordinate {value} is outside the allowed range "
                f"{config.MIN_COORD}-{config.MAX_COORD}."
            )
        result.append(value)
    return result


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty for every order the rider already holds. The lowest score
    wins, which balances distance against workload. Ties go to the lower id.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    from path_planner import PathPlanner

    riders = globalvar.get_value("riders") or []
    best: Optional["Rider"] = None
    best_score = 0.0
    penalty = config.SETTINGS["load_penalty"]
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.restaurant_pos)
        score = distance + penalty * len(rider.orders)
        if best is None or score < best_score or (
            score == best_score and rider.rider_id < best.rider_id
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        order_counter: Number of orders created by this manager.
    """

    def __init__(self) -> None:
        """Initialise an empty order manager."""
        self.order_counter = 0

    def create_order(self, coords: Sequence[int]) -> Order:
        """Validate coordinates and create a new order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order, already recorded in the global order list.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinates(list(coords))
        order = Order((values[0], values[1]), (values[2], values[3]))
        self.order_counter += 1
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order: Order) -> None:
        """Remove an order that could not be dispatched.

        Args:
            order: Order to cancel.
        """
        orders = globalvar.get_value("orders") or []
        if order in orders:
            orders.remove(order)
        order.update_status(STATUS_CANCELLED)

    def get_orders(self) -> List[Order]:
        """Return a copy of all recorded orders."""
        return list(globalvar.get_value("orders") or [])
