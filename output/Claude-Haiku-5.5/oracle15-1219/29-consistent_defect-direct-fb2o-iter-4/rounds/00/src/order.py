"""Order assignment: rider selection and the OrderManager.

Assignment strategy: the rider with the fewest active orders is preferred.
Ties are broken by Euclidean distance from the rider to the restaurant:
``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
"""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_CREATED, Order
from rider import Rider

logger = logging.getLogger("dispatch.order")

MAX_INPUT_COORDINATE = 1000


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the best rider for an order.

    Args:
        order: The order needing a rider.

    Returns:
        The rider with the fewest active orders (ties broken by Euclidean
        distance to the restaurant), or ``None`` if there are no riders.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.res_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, float, int]] = None
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        key = (len(rider.active_orders()), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, validates, and assigns orders."""

    @staticmethod
    def validate_coordinates(coords: Sequence[int]) -> List[int]:
        """Validate the four order coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The validated list of four integers.

        Raises:
            ValueError: If the count, type, or range is invalid.
        """
        if coords is None or len(coords) != 4:
            raise ValueError("expected exactly 4 coordinates")
        values: List[int] = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"coordinate {value!r} is not an integer")
            if not 0 <= value <= MAX_INPUT_COORDINATE:
                raise ValueError(
                    f"coordinate {value} out of range 0-{MAX_INPUT_COORDINATE}"
                )
            values.append(value)
        return values

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from user coordinates and register it globally.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created ``Order`` (status ``created``).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = self.validate_coordinates(coords)
        order = Order((values[0], values[1]), (values[2], values[3]))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        return order

    @staticmethod
    def pending_orders() -> List[Order]:
        """Return orders that have not yet been assigned, in creation order."""
        orders = globalvar.get_value("orders", []) or []
        return [order for order in orders if order.status == STATUS_CREATED]

    def assign_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign every pending order to the best available rider.

        Returns:
            A list of ``(order, rider)`` pairs for orders assigned this call.
        """
        assigned: List[Tuple[Order, Rider]] = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            assigned.append((order, rider))
        return assigned

    @staticmethod
    def completed_orders() -> List[Order]:
        """Return all completed orders in creation order."""
        orders = globalvar.get_value("orders", []) or []
        return [order for order in orders if order.status == "completed"]
