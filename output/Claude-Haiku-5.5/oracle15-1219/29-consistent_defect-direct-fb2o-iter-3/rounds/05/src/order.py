"""Order management: validation, creation, rider assignment and lookup."""

import logging
from typing import List, Optional, Sequence

from globalvar import get_value, set_value
from order_model import STATUS_PENDING, Order, manhattan_distance
from rider import Rider

logger = logging.getLogger(__name__)

MIN_INPUT_COORD = 0
MAX_INPUT_COORD = 1000


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Selection is distance-first. The rider with the smallest Manhattan
    distance to the restaurant wins. Ties are broken by the fewest active
    orders, then by the lowest rider id.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None when no riders exist.
    """
    riders = get_value("riders", []) or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        distance = manhattan_distance(rider.position, order.res_pos)
        return (distance, len(rider.active_orders()), rider.rider_id)

    return min(riders, key=sort_key)


def validate_point(pos: Sequence[int], label: str) -> tuple:
    """Validate an ``[x, y]`` coordinate pair.

    Args:
        pos: Two values that must be integers in the range 0-1000.
        label: Name used in error messages.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the pair is malformed, not integer, or out of range.
    """
    try:
        x, y = pos
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} location needs exactly two coordinates") from exc
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not MIN_INPUT_COORD <= value <= MAX_INPUT_COORD:
            raise ValueError(
                f"{label} coordinate {value} is out of range "
                f"({MIN_INPUT_COORD}-{MAX_INPUT_COORD})"
            )
    return x, y


class OrderManager:
    """Creates orders, assigns them to riders and provides lookups."""

    @staticmethod
    def _orders() -> List[Order]:
        """Return the global order list, creating it if necessary."""
        orders = get_value("orders")
        if orders is None:
            orders = []
            set_value("orders", orders)
        return orders

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Validate coordinates, create a pending order and store it.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        restaurant = validate_point(res_pos, "restaurant")
        customer = validate_point(cus_pos, "customer")
        order = Order(restaurant, customer)
        self._orders().append(order)
        logger.info("Created order %s: %s -> %s", order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign a pending order to the best rider.

        The order is appended to the rider's order list and its status is
        updated.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def pending_orders(self) -> List[Order]:
        """Return orders that are not yet assigned to any rider."""
        return [o for o in self._orders() if o.status == STATUS_PENDING]

    def all_orders(self) -> List[Order]:
        """Return a copy of the list of all orders."""
        return list(self._orders())

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [o for o in self._orders() if not o.is_active]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given id, or None."""
        for order in self._orders():
            if order.id == order_id:
                return order
        return None
