"""Order lifecycle management: creation, dispatch and pending queue."""

import logging

from order import find_best_rider_for_order
from order_model import STATUS_COMPLETED, Order
from rider import STATE_IDLE

logger = logging.getLogger("fooddispatch.order_manager")


class OrderManager:
    """Creates orders, dispatches them to riders and tracks their state."""

    def __init__(self, system):
        """Create an order manager bound to a system manager.

        Args:
            system: The ``SystemManager`` providing riders and recruitment.
        """
        self.system = system
        self.orders = []
        self.pending = []

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Create and register a new order.

        Args:
            restaurant_x: Restaurant X coordinate (0-800).
            restaurant_y: Restaurant Y coordinate (0-800).
            customer_x: Customer X coordinate (0-800).
            customer_y: Customer Y coordinate (0-800).

        Returns:
            The newly created ``Order``.
        """
        order = Order((restaurant_x, restaurant_y),
                      (customer_x, customer_y))
        self.orders.append(order)
        return order

    def dispatch_order(self, order):
        """Assign an order to the best rider, recruiting if necessary.

        A new rider is recruited when no rider is idle and the funds allow.
        If no rider can take the order, it is placed in the pending queue.

        Args:
            order: The ``Order`` to dispatch.

        Returns:
            Tuple ``(rider, new_rider)`` where ``rider`` is the assigned
            ``Rider`` or None, and ``new_rider`` is True if a rider was
            recruited during this call.
        """
        new_rider = False
        riders = self.system.riders
        if not any(r.state == STATE_IDLE for r in riders) \
                and self.system.can_recruit():
            self.system.recruit_rider()
            new_rider = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            logger.info("order %d queued: no rider available", order.id)
            return None, new_rider

        if order in self.pending:
            self.pending.remove(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider

    def retry_pending(self):
        """Attempt to dispatch every queued order once."""
        for order in list(self.pending):
            self.dispatch_order(order)

    def completed_orders(self):
        """Return all orders that have been delivered.

        Returns:
            List of completed ``Order`` objects.
        """
        return [o for o in self.orders if o.status == STATUS_COMPLETED]
