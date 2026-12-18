"""Order assignment: rider selection and order lifecycle management."""

import logging

import globalvar
from order_model import Order, STATUS_PENDING

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Choose the best rider for an order.

    The primary criterion is distance: the Manhattan distance from the rider's
    current position to the restaurant. Ties are broken by the fewest active
    orders, then by rider id.

    Args:
        order: The Order to assign.

    Returns:
        Rider | None: The chosen rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def key(rider):
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        return (distance, rider.active_order_count, rider.rider_id)

    return min(riders, key=key)


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_x, res_y, cus_x, cus_y):
        """Create an order and register it in the global order list.

        Args:
            res_x: Restaurant x coordinate (0-1000).
            res_y: Restaurant y coordinate (0-1000).
            cus_x: Customer x coordinate (0-1000).
            cus_y: Customer y coordinate (0-1000).

        Returns:
            Order: The newly created order in the pending state.
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        globalvar.get_value("orders").append(order)
        logger.info("Created order #%s", order.id)
        return order

    def pending_orders(self):
        """Return orders waiting to be assigned."""
        return [o for o in self.all_orders() if o.status == STATUS_PENDING]

    def assign_order(self, order):
        """Assign an order to the best rider and activate it if possible.

        Args:
            order: A pending Order.

        Returns:
            Rider: The rider that received the order.

        Raises:
            ValueError: If the order is not pending.
            RuntimeError: If no rider is available.
        """
        if order.status != STATUS_PENDING:
            raise ValueError(f"order #{order.id} is already {order.status}")
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.start_next_order()
        logger.info("Assigned order #%s to rider #%s", order.id, rider.rider_id)
        return rider

    def all_orders(self):
        """Return every order created in this session."""
        return list(globalvar.get_value("orders") or [])

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
