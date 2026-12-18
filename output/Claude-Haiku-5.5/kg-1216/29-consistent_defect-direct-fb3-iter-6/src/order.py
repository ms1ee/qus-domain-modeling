"""Order management: assignment of orders to riders.

``find_best_rider_for_order`` chooses riders with the fewest active orders
first (the load-balancing rule), then the nearest by Euclidean distance
``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``, with rider ID
as a deterministic tie-breaker.
"""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Sequence

import globalvar
from order_model import STATUS_ASSIGNED, Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)

MAP_MAX_INPUT = 1000
COORD_COUNT = 4


def euclidean_distance(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    min_load = min(len(rider.active_orders()) for rider in riders)
    candidates = [r for r in riders if len(r.active_orders()) == min_load]
    return min(
        candidates,
        key=lambda r: (euclidean_distance((r.x, r.y), order.res_pos), r.rider_id),
    )


class OrderManager:
    """Creates, assigns and tracks orders."""

    def _all_orders(self) -> List[Order]:
        """Return the list of all orders stored in the global store."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def _pending(self) -> List[Order]:
        """Return the list of orders waiting for a rider."""
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            pending = []
            globalvar.set_value("pending_orders", pending)
        return pending

    def create_order(self, restaurant: Sequence[int], customer: Sequence[int]) -> Order:
        """Create a new pending order from raw coordinates.

        Args:
            restaurant: ``(x, y)`` restaurant coordinates (0-1000).
            customer: ``(x, y)`` customer coordinates (0-1000).

        Returns:
            The newly created Order, added to the pending queue.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        values = list(restaurant) + list(customer)
        if len(values) != COORD_COUNT:
            raise ValueError("Exactly four coordinates are required")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("Coordinates must be integers")
            if not 0 <= value <= MAP_MAX_INPUT:
                raise ValueError(f"Coordinate {value} is outside 0-{MAP_MAX_INPUT}")
        order = Order((restaurant[0], restaurant[1]), (customer[0], customer[1]))
        self._all_orders().append(order)
        self._pending().append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign a pending order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = self._pending()
        if order in pending:
            pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def pending_orders(self) -> List[Order]:
        """Return orders not yet assigned to a rider."""
        return list(self._pending())

    def all_orders(self) -> List[Order]:
        """Return every order created during this run."""
        return list(self._all_orders())

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self._all_orders() if o.status != "completed"]
