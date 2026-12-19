"""Order management: creation, assignment, completion and rider selection."""

import logging
import math
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

import globalvar
from order_model import ORDER_COMPLETED, ORDER_PENDING, Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger("dispatch.order")

COORD_MIN = 0
COORD_MAX = 1000


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order using a distance-first strategy.

    The rider with the smallest Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` is
    chosen.  Ties are broken by the fewest active orders, then by rider ID.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.restaurant_x, order.restaurant_y

    def sort_key(rider: "Rider"):
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return (distance, rider.order_count(), rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def __init__(self, system: Any) -> None:
        """Create the order manager.

        Args:
            system: The SystemManager used for funds, idle counts and recruitment.
        """
        self.system = system

    @staticmethod
    def validate_coordinates(values: Sequence[Any]) -> List[int]:
        """Validate four order coordinates.

        Args:
            values: Four raw values ``[res_x, res_y, cus_x, cus_y]``.

        Returns:
            The values converted to integers.

        Raises:
            TypeError: If a value is not an integer.
            ValueError: If a value is outside ``[0, 1000]``.
        """
        if len(values) != 4:
            raise ValueError("exactly four coordinates are required")
        result: List[int] = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"coordinate {value!r} is not an integer")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}")
            result.append(value)
        return result

    def create_order(self, restaurant_pos: Sequence[int],
                     customer_pos: Sequence[int]) -> Order:
        """Create an order and register it in the global order list.

        Args:
            restaurant_pos: Restaurant coordinates ``(x, y)``.
            customer_pos: Customer coordinates ``(x, y)``.

        Returns:
            The newly created Order.
        """
        rx, ry, cx, cy = self.validate_coordinates(
            [restaurant_pos[0], restaurant_pos[1], customer_pos[0], customer_pos[1]])
        order = Order((rx, ry), (cx, cy))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def all_orders(self) -> List[Order]:
        """Return every order created so far."""
        return list(globalvar.get_value("orders") or [])

    def pending_orders(self) -> List[Order]:
        """Return orders that have not been assigned to a rider yet."""
        return [o for o in self.all_orders() if o.status == ORDER_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == ORDER_COMPLETED]

    def _ensure_capacity(self) -> Optional["Rider"]:
        """Recruit a rider when pending orders exceed idle riders.

        Returns:
            The newly recruited rider, or None.
        """
        pending = len(self.pending_orders())
        if pending > self.system.idle_rider_count():
            return self.system.recruit_rider()
        return None

    def _try_assign(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best rider if one exists.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.accept_order(order)
        return rider

    def submit_order(self, restaurant_pos: Sequence[int],
                     customer_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order, recruit a rider if needed, and assign it.

        Args:
            restaurant_pos: Restaurant coordinates ``(x, y)``.
            customer_pos: Customer coordinates ``(x, y)``.

        Returns:
            Dict with keys ``order``, ``rider`` (or None) and ``new_rider``
            (the recruited Rider or None).
        """
        order = self.create_order(restaurant_pos, customer_pos)
        new_rider = self._ensure_capacity()
        rider = self._try_assign(order)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def dispatch_pending(self) -> int:
        """Try to assign every pending order (called each tick).

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in self.pending_orders():
            self._ensure_capacity()
            if self._try_assign(order) is not None:
                assigned += 1
        return assigned
