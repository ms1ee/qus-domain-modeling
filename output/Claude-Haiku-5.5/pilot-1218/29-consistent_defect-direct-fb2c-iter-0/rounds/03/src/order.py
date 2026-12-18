"""Order creation, rider assignment and the best-rider selection strategy."""

import logging
import math
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

import globalvar
from order_model import (
    COORD_MAX,
    COORD_MIN,
    ORDER_COMPLETED,
    ORDER_PENDING,
    Order,
)

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider that should receive an order.

    The strategy is distance-first. The Euclidean distance from each rider's
    position to the restaurant is computed as
    sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2). Ties are broken by
    the number of active orders (fewest first), then by rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rest_x, rest_y = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        load = len(rider.active_orders())
        key = (distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Create, assign and track delivery orders."""

    @staticmethod
    def validate_coordinates(values: Sequence[Any]) -> List[int]:
        """Validate four raw coordinate tokens.

        Args:
            values: Sequence of [restaurant_x, restaurant_y, customer_x,
                customer_y] values, typically strings from user input.

        Returns:
            The four values converted to int.

        Raises:
            ValueError: If the count is wrong, a value is not an integer,
                or a value is outside 0-1000.
        """
        if len(values) != 4:
            raise ValueError(
                "Exactly four coordinates are required: "
                "restaurant_x restaurant_y customer_x customer_y.")
        result: List[int] = []
        for raw in values:
            try:
                number = int(str(raw).strip())
            except (TypeError, ValueError):
                raise ValueError(f"'{raw}' is not an integer coordinate.")
            if not COORD_MIN <= number <= COORD_MAX:
                raise ValueError(
                    f"Coordinate {number} is outside the range "
                    f"{COORD_MIN}-{COORD_MAX}.")
            result.append(number)
        return result

    def create_order(self, coords: Sequence[Any]) -> Order:
        """Validate coordinates and create a pending order.

        Args:
            coords: Four coordinate values [rx, ry, cx, cy].

        Returns:
            The newly created Order, which is stored in the global order list.
        """
        values = self.validate_coordinates(coords)
        order = Order(values[0:2], values[2:4])
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def all_orders(self) -> List[Order]:
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []) or [])

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.all_orders() if o.status == ORDER_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == ORDER_COMPLETED]

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign one order to the best rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> Dict[int, "Rider"]:
        """Assign every pending order that can be assigned.

        Returns:
            Mapping from order ID to the rider that received the order.
        """
        assignments: Dict[int, "Rider"] = {}
        for order in self.pending_orders():
            rider = self.assign_order(order)
            if rider is not None:
                assignments[order.id] = rider
        return assignments
