"""Order management and distance-first rider assignment with load balancing."""

import logging
from typing import List, Optional, Sequence

import globalvar
from config import MAX_COORD, MIN_COORD
from order_model import STATUS_CANCELLED, Order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch")

LOAD_PENALTY = 150
BUSY_PENALTY = 50

_planner = PathPlanner()


def parse_order_coordinates(values: Sequence[object]) -> List[int]:
    """Validate the four raw order coordinates.

    Args:
        values: Sequence of four values ``[restaurant_x, restaurant_y,
            customer_x, customer_y]`` (strings or integers).

    Returns:
        The four coordinates as integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside the 0-800 range.
    """
    if len(values) != 4:
        raise ValueError(
            "expected four coordinates: restaurant_x restaurant_y customer_x customer_y"
        )
    result: List[int] = []
    for raw in values:
        text = str(raw).strip()
        try:
            number = int(text)
        except ValueError:
            raise ValueError(f"'{text}' is not an integer coordinate") from None
        if not MIN_COORD <= number <= MAX_COORD:
            raise ValueError(
                f"coordinate {number} is out of range {MIN_COORD}-{MAX_COORD}"
            )
        result.append(number)
    return result


def _orders_list() -> List[Order]:
    """Return the shared order list, creating it when missing."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


class OrderManager:
    """Creates, assigns, cancels and lists orders."""

    def create_order(self, values: Sequence[object]) -> Order:
        """Validate coordinates and create a new tracked order.

        Args:
            values: Four raw coordinates.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        restaurant_x, restaurant_y, customer_x, customer_y = parse_order_coordinates(values)
        order = Order((restaurant_x, restaurant_y), (customer_x, customer_y))
        _orders_list().append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order #%d to rider #%d", order.id, rider.rider_id)

    def cancel(self, order: Order) -> None:
        """Cancel an order and remove it from the active order list.

        Args:
            order: Order to cancel.
        """
        order.status = STATUS_CANCELLED
        orders = _orders_list()
        if order in orders:
            orders.remove(order)

    def all_orders(self) -> List[Order]:
        """Return every tracked order (completed orders included)."""
        return list(_orders_list())

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed or cancelled."""
        return [order for order in _orders_list() if order.is_active()]


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant,
    plus a load penalty per already-assigned order, plus a small penalty for
    riders that are currently busy. The lowest score wins; ties go to the
    lower rider id. This favours nearby idle riders while balancing load.

    Args:
        order: The order needing a rider.

    Returns:
        The best Rider, or None if no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_score: Optional[int] = None
    target = order.restaurant_pos
    for rider in riders:
        distance = _planner.manhattan(rider.position, target)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if rider.state != STATE_IDLE:
            score += BUSY_PENALTY
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best
