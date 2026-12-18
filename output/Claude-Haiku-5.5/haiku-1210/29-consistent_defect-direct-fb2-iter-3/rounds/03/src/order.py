"""Order management: creation, rider selection and assignment."""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the best rider for ``order``.

    Riders are ranked by the number of active orders they carry (fewest
    first, so the order always goes to the least-loaded rider), then by
    Euclidean distance from the rider to the restaurant, then by rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider.

    Raises:
        LookupError: If no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        raise LookupError("no riders available for assignment")

    def ranking(rider: "Rider") -> Tuple[int, float, int]:
        load = len(rider.active_orders())
        distance = math.hypot(rider.x - order.res_pos[0], rider.y - order.res_pos[1])
        return (load, distance, rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates orders, assigns them to riders and tracks their history."""

    @staticmethod
    def _orders() -> List[Order]:
        """Return the list of all orders."""
        return globalvar.get_value("orders", []) or []

    @staticmethod
    def _pending() -> List[Order]:
        """Return the list of orders waiting for a rider."""
        return globalvar.get_value("pending_orders", []) or []

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create a new pending order and register it.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        self._pending().append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best available rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        try:
            rider = find_best_rider_for_order(order)
        except LookupError:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self._pending():
            self._pending().remove(order)
        logger.info("Assigned order #%d to rider #%d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Assign every pending order that can currently be assigned.

        Returns:
            List of (order, rider) pairs for the orders that were assigned.
        """
        assigned: List[Tuple[Order, "Rider"]] = []
        for order in list(self._pending()):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def all_orders(self) -> List[Order]:
        """Return all orders, oldest first."""
        return list(self._orders())

    def pending_orders(self) -> List[Order]:
        """Return orders that are waiting for a rider."""
        return list(self._pending())

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [order for order in self._orders() if order.is_completed]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id``, or None.

        Args:
            order_id: Identifier to search for.
        """
        for order in self._orders():
            if order.id == order_id:
                return order
        return None
