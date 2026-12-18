"""Order assignment and management.

Assignment strategy: the rider with the fewest queued orders wins; ties
are broken by the shortest distance to the restaurant, then by rider id.
This gives load balancing while still preferring the closest rider.
"""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence

from globalvar import get_list, get_value, set_value
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - imported for type hints only
    from rider import Rider

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order``.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen rider, or ``None`` when no rider exists yet.
    """
    riders = get_value("riders") or []
    if not riders:
        return None
    rest_x, rest_y = order.res_pos

    def sort_key(rider: "Rider"):
        """Rank riders by load, then distance to the restaurant, then id."""
        distance = abs(rider.x - rest_x) + abs(rider.y - rest_y)
        return len(rider.orders), distance, rider.rider_id

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns and tracks orders.

    Orders are stored in the global list ``"orders"``; orders that are not
    yet assigned are kept in ``"pending_orders"``.
    """

    def __init__(self) -> None:
        """Ensure the order containers exist in global storage."""
        get_list("orders")
        get_list("pending_orders")

    @property
    def orders(self) -> List[Order]:
        """Return every order ever created (live list)."""
        return get_list("orders")

    @property
    def pending(self) -> List[Order]:
        """Return orders that still wait for a rider (live list)."""
        return get_list("pending_orders")

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order and enqueue it as pending.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or ``None`` if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        LOGGER.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> int:
        """Try to assign every pending order.

        Returns:
            Number of orders that were assigned.
        """
        assigned = 0
        for order in list(self.pending):
            if self.assign_order(order) is not None:
                assigned += 1
        return assigned

    def completed_orders(self) -> List[Order]:
        """Return all orders with status ``completed``."""
        return [o for o in self.orders if o.status == "completed"]
