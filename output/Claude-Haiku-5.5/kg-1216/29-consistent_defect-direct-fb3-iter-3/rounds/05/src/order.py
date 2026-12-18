"""Order assignment: rider selection and the order manager."""

import logging
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order, manhattan

if TYPE_CHECKING:  # pragma: no cover - imported for type hints only
    from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider that should receive ``order``.

    Strategy (distance-first):
        1. Smallest Manhattan distance from the rider's current position to
           the restaurant.
        2. Fewest currently active orders (load balancing tie-breaker).
        3. Lowest rider ID (deterministic final tie-breaker).

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen Rider, or None if no riders exist yet.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider: "Rider"):
        distance = manhattan((rider.x, rider.y), tuple(order.res_pos))
        load = len(rider.active_orders())
        return (distance, load, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Order:
        """Create an order, store it in history and add it to the pending queue.

        Args:
            res_x: Restaurant x coordinate (0-1000).
            res_y: Restaurant y coordinate (0-1000).
            cus_x: Customer x coordinate (0-1000).
            cus_y: Customer y coordinate (0-1000).

        Returns:
            The newly created Order.
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("order %s created", order.id)
        return order

    def assign_order(self, order: Order, rider: "Rider") -> None:
        """Bind ``order`` to ``rider`` by updating the order and appending it.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)

    def dispatch_pending(self) -> List[Order]:
        """Assign every pending order that a rider can take.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        pending = globalvar.get_value("pending_orders")
        while pending:
            rider = find_best_rider_for_order(pending[0])
            if rider is None:
                break
            order = pending.pop(0)
            self.assign_order(order, rider)
            assigned.append(order)
        return assigned

    def pending_count(self) -> int:
        """Return the number of orders waiting for a rider."""
        return len(globalvar.get_value("pending_orders") or [])

    def completed_orders(self) -> List[Order]:
        """Return all orders that have been delivered."""
        return [o for o in (globalvar.get_value("orders") or [])
                if o.status == "completed"]
