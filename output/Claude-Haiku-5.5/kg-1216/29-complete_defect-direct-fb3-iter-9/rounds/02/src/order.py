"""Order assignment and lifecycle management."""

import logging
from typing import List, Optional, Tuple

import globalvar
from config import LOAD_PENALTY, MAX_ORDERS_PER_RIDER
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order, manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Choose the best rider for ``order`` using distance with load balancing.

    Score for each eligible rider::

        score = distance(rider, restaurant) + LOAD_PENALTY * len(rider.orders)

    The closest rider wins, but riders already holding orders are penalised so
    that work spreads across the fleet. Riders at the order cap are skipped.
    Ties are broken by the lower rider ID.

    Args:
        order: Order whose ``res_pos`` is the pickup point.

    Returns:
        The chosen Rider, or None if no rider is eligible.
    """
    best = None
    best_key = None
    for rider in globalvar.get_value("riders", []) or []:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        key = (distance + LOAD_PENALTY * load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, queues, assigns, and reports on orders.

    The full order history is stored in the ``"orders"`` global; the pending
    queue is derived from each order's status.
    """

    @staticmethod
    def _history_list() -> list:
        """Return the global order list, creating it if necessary."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The new pending Order.
        """
        order = Order(res_pos, cus_pos)
        self._history_list().append(order)
        logger.info("Created order #%s", order.id)
        return order

    def history(self) -> List[Order]:
        """Return a copy of every order created so far."""
        return list(self._history_list())

    def pending_orders(self) -> List[Order]:
        """Return orders not yet assigned to a rider."""
        return [o for o in self._history_list() if o.status == STATUS_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self._history_list() if o.status == STATUS_COMPLETED]

    def assign_order(self, order: Order):
        """Assign a pending order to the best available rider.

        Args:
            order: A pending Order.

        Returns:
            The rider the order was assigned to, or None if none is available.

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != STATUS_PENDING:
            raise ValueError(f"order #{order.id} is not pending")
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, object]]:
        """Try to assign every pending order, oldest first.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assigned: List[Tuple[Order, object]] = []
        for order in self.pending_orders():
            rider = self.assign_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned


def find_order_by_id(order_id: int) -> Optional[Order]:
    """Look up an order in the global history by its ID."""
    for order in globalvar.get_value("orders", []) or []:
        if order.id == order_id:
            return order
    return None
