"""Order assignment and order lifecycle management.

Assignment strategy: the rider closest to the restaurant (Euclidean distance)
receives the order. Ties are broken by the rider with the fewest active
orders, then by rider ID. Orders that cannot be assigned remain in the pending
queue and are retried on later dispatch cycles.
"""

import logging
import math
from typing import Any, Dict, List, Sequence

from globalvar import get_value, set_value
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")

COORD_MIN = 0
COORD_MAX = 1000


def find_best_rider_for_order(order: Order) -> Rider:
    """Find the rider best suited to serve an order.

    Uses the Euclidean distance ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``
    to the restaurant. The rider with the smallest distance is selected; ties
    are resolved by fewest active orders and then by rider ID.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider.

    Raises:
        LookupError: If no riders exist.
    """
    riders: List[Rider] = get_value("riders") or []
    if not riders:
        raise LookupError("no riders available for assignment")
    res_x, res_y = order.res_pos

    def _key(rider: Rider) -> tuple:
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        return (round(distance, 6), len(rider.active_orders()), rider.rider_id)

    return min(riders, key=_key)


class OrderManager:
    """Creates, queues, assigns, and tracks delivery orders."""

    def __init__(self) -> None:
        """Ensure the order and pending-queue containers exist in the global store."""
        if get_value("orders") is None:
            set_value("orders", [])
        if get_value("pending_orders") is None:
            set_value("pending_orders", [])

    @property
    def orders(self) -> List[Order]:
        """Full order history."""
        return get_value("orders")

    @property
    def pending(self) -> List[Order]:
        """Orders waiting for a rider."""
        return get_value("pending_orders")

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> None:
        """Validate four integer coordinates.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count is wrong, a value is not an integer, or a
                value is outside 0-1000.
        """
        if len(values) != 4:
            raise ValueError("an order requires exactly four coordinates")
        for value in values:
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"coordinate must be an integer, got {value!r}")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"coordinate {value} is outside {COORD_MIN}-{COORD_MAX}")

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order, record it in the history, and queue it for dispatch.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The created Order (status ``"pending"``).

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.validate_coordinates([res_pos[0], res_pos[1], cus_pos[0], cus_pos[1]])
        order = Order(res_pos, cus_pos, start_tick=int(get_value("tick", 0) or 0))
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign_order(self, order: Order, rider: Rider) -> Rider:
        """Assign an order to a rider.

        The order is appended to the rider's order list and the order records
        the rider's ID. The order is removed from the pending queue.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.

        Returns:
            The rider that received the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def assign(self, order: Order) -> Rider:
        """Select the best rider for an order and assign it.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order.
        """
        rider = find_best_rider_for_order(order)
        return self.assign_order(order, rider)

    def dispatch_pending(self, system: Any) -> List[Dict[str, Any]]:
        """Assign queued orders, recruiting riders when needed.

        For each pending order (FIFO), the system may recruit a rider when the
        pending count exceeds the number of idle riders and funds allow. The
        order is then assigned to the best rider. Dispatch stops when no rider
        is available.

        Args:
            system: SystemManager providing ``recruit_if_needed`` and ``riders``.

        Returns:
            List of dictionaries with keys ``"order"``, ``"rider"``, and
            ``"recruited"`` (True when a rider was created for this dispatch).
        """
        results: List[Dict[str, Any]] = []
        while self.pending:
            order = self.pending[0]
            new_rider = system.recruit_if_needed(len(self.pending))
            if not (get_value("riders") or []):
                break
            rider = self.assign(order)
            results.append(
                {"order": order, "rider": rider, "recruited": new_rider is not None}
            )
        return results

    def completed_orders(self) -> List[Order]:
        """Return all completed orders from the history."""
        return [order for order in self.orders if order.status == Order.COMPLETED]
