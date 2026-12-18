"""Order management: rider selection, dispatch and the pending queue."""

import logging

from globalvar import get_value
from grid import manhattan
from order_model import Order

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200  # distance-equivalent penalty per already-assigned order


def find_best_rider_for_order(order) -> "Rider | None":
    """Select the best rider for an order.

    The strategy is distance-first (closest rider to the restaurant). Each
    order already held by a rider adds ``LOAD_PENALTY`` to its score, which
    balances load among competing riders. Ties are broken by lower rider ID.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or None if no rider is available.
    """
    riders = get_value("riders") or []
    best = None
    best_score = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if best_score is None or (score, rider.rider_id) < (best_score, best.rider_id):
            best = rider
            best_score = score
    if best is None:
        logger.debug("No rider available for order #%d", order.id)
    return best


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def __init__(self, recruiter=None) -> None:
        """Create the manager.

        Args:
            recruiter: Optional callable with no arguments that recruits riders
                when funds allow and returns the number recruited.
        """
        self._recruiter = recruiter

    def create_order(self, restaurant_pos, customer_pos) -> Order:
        """Create an order from raw coordinates and store it.

        Args:
            restaurant_pos: ``(x, y)`` restaurant position (0-800).
            customer_pos: ``(x, y)`` customer position (0-800).

        Returns:
            The newly created ``Order``.
        """
        order = Order(restaurant_pos, customer_pos)
        get_value("orders").append(order)
        logger.info("Order #%d created", order.id)
        return order

    def dispatch(self, order: Order) -> bool:
        """Try to assign an order to the best rider.

        If no rider exists, the recruiter is invoked once. If the order still
        cannot be assigned it is placed in the pending queue.

        Returns:
            True if the order was assigned to a rider, False if it is pending.
        """
        if order.rider_id is not None:
            return True
        if order.status == "completed":
            return False

        pending = get_value("pending_orders")
        rider = find_best_rider_for_order(order)
        if rider is None and self._recruiter is not None and self._recruiter() > 0:
            rider = find_best_rider_for_order(order)

        if rider is None:
            order.status = "waiting"
            if not any(o is order for o in pending):
                pending.append(order)
            return False

        pending[:] = [o for o in pending if o is not order]
        order.assign_to(rider.rider_id)
        return True

    def process_pending(self) -> int:
        """Attempt to dispatch every pending order.

        Returns:
            The number of orders assigned during this call.
        """
        assigned = 0
        for order in list(get_value("pending_orders") or []):
            if self.dispatch(order):
                assigned += 1
        return assigned
