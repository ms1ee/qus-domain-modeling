"""Order management: creation, rider assignment and history queries."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Sequence, Any

import globalvar
from config import MAP_SIZE, SETTINGS
from order_model import Order
from path_planner import manhattan

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider's current position to
    the restaurant plus a load penalty per already-assigned order. This keeps
    the assignment distance-first while balancing load across riders.

    Args:
        order: The order needing a rider.

    Returns:
        The best rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional["Rider"] = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        score = distance + int(SETTINGS["load_penalty"]) * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns, and tracks food delivery orders."""

    @staticmethod
    def validate_coordinates(values: Sequence[Any]) -> List[int]:
        """Validate the four-element order input ``[rx, ry, cx, cy]``.

        Args:
            values: Sequence of four integers in the range 0-800.

        Returns:
            The validated values as a list of ints.

        Raises:
            ValueError: If the length, type or range is invalid.
        """
        if len(values) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        result: List[int] = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"coordinate must be an integer, got {value!r}")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
            result.append(value)
        return result

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four validated integer coordinates.

        Returns:
            The newly created order, which is also recorded in the order list.
        """
        rx, ry, cx, cy = self.validate_coordinates(list(coords))
        tick = int(globalvar.get_value("tick", 0))
        order = Order((rx, ry), (cx, cy), created_at=tick)
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        return order

    def assign(self, order: Order, rider: "Rider") -> None:
        """Attach an order to a rider's order list.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        if order in rider.orders:
            return
        rider.orders.append(order)
        order.assign_to(rider.rider_id)

    def assign_best(self, order: Order) -> "Rider":
        """Find the best rider for an order and assign it.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order.

        Raises:
            RuntimeError: If there are no riders available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available for this order")
        self.assign(order, rider)
        return rider

    def cancel(self, order: Order) -> None:
        """Remove an order that could not be dispatched from the order list."""
        orders = globalvar.get_value("orders", []) or []
        if order in orders:
            orders.remove(order)

    def all_orders(self) -> List[Order]:
        """Return every order ever created in this session."""
        return list(globalvar.get_value("orders", []) or [])

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if o.status != Order.COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == Order.COMPLETED]

    def find(self, order_id: int) -> Optional[Order]:
        """Return the order with the given ID, or None."""
        for order in self.all_orders():
            if order.id == order_id:
                return order
        return None
