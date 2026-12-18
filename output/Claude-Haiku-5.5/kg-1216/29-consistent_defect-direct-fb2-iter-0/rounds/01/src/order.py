"""Order management: creation, rider selection and assignment."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


def _riders() -> List[Rider]:
    """Return the global rider list."""
    return globalvar.get_value("riders") or []


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the rider that should receive ``order``.

    The rider with the fewest active orders wins. Ties are broken by the
    Euclidean distance ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``
    and then by rider id.

    Args:
        order: The pending order to assign.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = _riders()
    if not riders:
        return None
    rest_x, rest_y = order.res_pos
    return min(
        riders,
        key=lambda r: (
            len(r.active_orders()),
            math.sqrt((r.x - rest_x) ** 2 + (r.y - rest_y) ** 2),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns, cancels and queries orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order: Order) -> None:
        """Remove a pending order from the order list.

        Args:
            order: The order to cancel.
        """
        orders = globalvar.get_value("orders")
        if order in orders:
            orders.remove(order)
        order.status = "cancelled"

    def all_orders(self) -> List[Order]:
        """Return every order in creation order."""
        return list(globalvar.get_value("orders") or [])

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor cancelled."""
        return [o for o in self.all_orders() if o.status not in ("completed", "cancelled")]

    def get_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by id.

        Args:
            order_id: Identifier to search for.

        Returns:
            The matching Order, or None.
        """
        return next((o for o in self.all_orders() if o.id == order_id), None)
