"""Order assignment: rider selection and order lifecycle management."""

import logging
from typing import List, Optional, Sequence, Tuple

from globalvar import get_config, get_value
from order_model import Order

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order):
    """Select the best rider for an order.

    The strategy is distance-first: the rider closest to the restaurant wins.
    Each order already queued on a rider adds a load penalty, which balances
    work across riders. Riders that already hold the maximum number of
    orders are skipped. Ties are broken by the lower rider id.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None when no rider can accept the order.
    """
    riders = get_value("riders", []) or []
    max_orders = int(get_config("max_orders_per_rider", 3))
    penalty = int(get_config("load_penalty", 100))
    rx, ry = order.restaurant_pos

    best = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns, and settles orders.

    Attributes:
        order_history: Every order created since startup.
    """

    def __init__(self) -> None:
        """Initialise empty order history and open order list."""
        self.order_history: List[Order] = []
        self._open: List[Order] = []

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant coordinate ``(x, y)``.
            cus_pos: Customer coordinate ``(x, y)``.

        Returns:
            The newly created Order (status ``pending`` until assigned).
        """
        order = Order(res_pos, cus_pos)
        self.order_history.append(order)
        self._open.append(order)
        logger.info("Order %s created", order.id)
        return order

    def try_assign(self, order: Order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if the order stays
            pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = Order.PENDING
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, object]]:
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` pairs assigned in this call.
        """
        assigned = []
        for order in self._open:
            if order.status == Order.PENDING:
                rider = self.try_assign(order)
                if rider is not None:
                    assigned.append((order, rider))
        return assigned

    def collect_completed(self) -> List[Order]:
        """Remove and return orders that finished delivery since last call."""
        done = [o for o in self._open if o.status == Order.COMPLETED]
        self._open = [o for o in self._open if o.status != Order.COMPLETED]
        return done

    def open_orders(self) -> List[Order]:
        """Return orders that have not been delivered yet."""
        return list(self._open)

    def get_order(self, order_id: int) -> Optional[Order]:
        """Look up an order in the history by identifier."""
        for order in self.order_history:
            if order.id == order_id:
                return order
        return None
