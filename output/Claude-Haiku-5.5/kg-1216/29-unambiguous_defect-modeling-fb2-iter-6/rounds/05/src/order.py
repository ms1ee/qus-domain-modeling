"""Order management: rider selection and order lifecycle bookkeeping."""

import logging
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order, STATUS_COMPLETED

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

import config

logger = logging.getLogger(__name__)


def _rider_score(rider: "Rider", order: Order) -> float:
    """Return the assignment cost of ``rider`` for ``order`` (lower is better).

    The score is the Manhattan distance from the rider to the restaurant plus a
    load penalty per already-assigned order, which balances work across riders.
    """
    rx, ry = rider.position
    distance = abs(rx - order.restaurant_x) + abs(ry - order.restaurant_y)
    return distance + config.LOAD_PENALTY * len(rider.orders)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the most suitable rider for ``order``.

    The selection is distance-first with load balancing. Ties are broken by
    the lower rider identifier.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None when no riders exist.
    """
    riders: List["Rider"] = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    best = min(riders, key=lambda r: (_rider_score(r, order), r.rider_id))
    logger.debug("Best rider for order %d is rider %d", order.id, best.rider_id)
    return best


class OrderManager:
    """Creates, assigns and settles orders.

    Attributes:
        orders: Full order history (all statuses).
        next_order_id: Identifier that the next created order will receive.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.next_order_id = 1

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.next_order_id = order.id + 1
        return order

    def remove_order(self, order: Order) -> None:
        """Remove an order from the history, e.g. after rejection."""
        if order in self.orders:
            self.orders.remove(order)

    def assign(self, order: Order, rider: "Rider") -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def settle_completed(self) -> List[Order]:
        """Return newly completed orders exactly once for fee settlement."""
        settled: List[Order] = []
        for order in self.orders:
            if order.status == STATUS_COMPLETED and not order.settled:
                order.settled = True
                settled.append(order)
        return settled

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.orders if o.status not in ("completed", "rejected")]

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
