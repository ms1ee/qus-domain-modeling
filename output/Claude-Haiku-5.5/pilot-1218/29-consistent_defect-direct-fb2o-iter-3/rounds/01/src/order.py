"""Order assignment and order management.

Assignment strategy: the candidate riders are those with the fewest active
orders; among them the rider closest to the restaurant (Euclidean distance,
sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)) is chosen.
"""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order``.

    Among the riders with the fewest active orders, returns the one closest
    to the restaurant. Ties are broken by rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    loads = {id(r): len(r.active_orders()) for r in riders}
    min_load = min(loads.values())
    candidates = [r for r in riders if loads[id(r)] == min_load]
    rx, ry = order.res_pos
    return min(
        candidates,
        key=lambda r: (math.sqrt((r.x - rx) ** 2 + (r.y - ry) ** 2), r.rider_id),
    )


class OrderManager:
    """Creates, assigns and tracks orders stored in the global order list."""

    @staticmethod
    def _orders() -> List[Order]:
        """Return the global order list, creating it if necessary."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create a pending order and add it to the order history.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        logger.info("Created order %d", order.id)
        return order

    def all_orders(self) -> List[Order]:
        """Return every order (pending, active and completed)."""
        return list(self._orders())

    def pending_orders(self) -> List[Order]:
        """Return orders that have not been assigned to a rider yet."""
        return [o for o in self._orders() if o.status == "pending"]

    def active_orders(self) -> List[Order]:
        """Return orders that are not completed."""
        return [o for o in self._orders() if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self._orders() if o.status == "completed"]

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        The order is appended to the rider's order list and the rider's
        state is synchronised immediately.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.sync_state()
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Assign every pending order that can be served right now.

        Returns:
            List of (order, rider) pairs for the newly assigned orders.
        """
        assigned: List[Tuple[Order, "Rider"]] = []
        for order in self.pending_orders():
            rider = self.assign_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned
