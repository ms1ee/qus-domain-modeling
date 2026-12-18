"""Order management: creation, rider assignment and settlement.

Assignment uses a distance-first strategy: the idle rider closest to the
restaurant receives the order. Ties are broken by the rider with the fewest
completed deliveries, which balances load across riders.
"""

import logging

from globalvar import get_value
from rider import IDLE

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Find the best available rider for an order.

    Candidates are idle riders with no assigned orders. The closest rider
    (Manhattan distance to the restaurant) wins; ties go to the rider with
    the fewest completed deliveries, then the lowest ID.

    Args:
        order: Order whose restaurant location is used for distance.

    Returns:
        The selected Rider, or None if no rider is currently available.
    """
    riders = get_value("riders", []) or []
    candidates = [r for r in riders if r.state == IDLE and not r.orders]
    if not candidates:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider):
        distance = abs(rider.x - res_x) + abs(rider.y - res_y)
        return (distance, rider.delivered_count, rider.rider_id)

    return min(candidates, key=sort_key)


class OrderManager:
    """Owns the order history and the queue of unassigned orders.

    Attributes:
        orders (list): All orders created during this session.
        pending (list): Orders waiting for a free rider (FIFO).
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create an order from user coordinates and store it.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        from order_model import Order

        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def dispatch(self, order):
        """Assign an order to the best rider, or queue it if none is free.

        Args:
            order: Order to dispatch.

        Returns:
            The assigned Rider, or None if the order was queued as pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        self._assign(order, rider)
        return rider

    def dispatch_pending(self):
        """Try to assign queued orders in FIFO order."""
        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self._assign(order, rider)

    def settle_completed(self):
        """Return completed orders that have not yet been paid out.

        Each returned order is marked as credited so it is counted once.

        Returns:
            List of newly completed Order objects.
        """
        newly_completed = []
        for order in self.orders:
            if order.status == "completed" and not order.credited:
                order.credited = True
                newly_completed.append(order)
        return newly_completed

    def cancel(self, order):
        """Cancel an order that could not be served.

        Args:
            order: Order to cancel.
        """
        order.status = "cancelled"
        if order in self.pending:
            self.pending.remove(order)
        logger.warning("Order %d cancelled", order.id)

    def find_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def active_orders(self):
        """Return orders that are neither completed nor cancelled."""
        return [o for o in self.orders if o.status not in ("completed", "cancelled")]

    def _assign(self, order, rider):
        """Attach ``order`` to ``rider`` and update bookkeeping."""
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
