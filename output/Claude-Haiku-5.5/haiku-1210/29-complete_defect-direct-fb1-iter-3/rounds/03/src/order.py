"""Order management: creation, rider assignment, and reporting."""

import logging

import globalvar
from order_model import Order, manhattan

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Find the closest rider to the order's restaurant.

    Selection is closest-rider-first: the rider with the smallest Manhattan
    distance to the restaurant wins. Ties are broken by the fewer number of
    assigned orders (load balancing), then by the lower rider ID.

    Args:
        order: The Order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    best = None
    best_key = None
    for rider in globalvar.get_value("riders", []):
        key = (manhattan(rider.position, order.res_pos),
               len(rider.orders), rider.rider_id)
        if best is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns, and reports on delivery orders."""

    def create_order(self, res_pos, cus_pos):
        """Create a pending order and register it globally.

        Args:
            res_pos: Restaurant raw coordinates ``[x, y]``.
            cus_pos: Customer raw coordinates ``[x, y]``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order #%d created", order.id)
        return order

    @staticmethod
    def fee_for(order):
        """Return the fee credited to funds when an order is accepted.

        Args:
            order: The Order being charged.

        Returns:
            Integer fee: base fee plus per-cell distance fee.
        """
        cfg = globalvar.get_value("config") or {}
        base = cfg.get("order_base_fee", 50)
        per_cell = cfg.get("fee_per_cell", 10)
        return int(base + per_cell * order.cell_distance())

    def assign(self, order):
        """Try to assign a pending order to the best available rider.

        Args:
            order: The pending Order.

        Returns:
            True if the order was assigned, False otherwise.
        """
        if order.status != "pending":
            return False
        rider = find_best_rider_for_order(order)
        if rider is None:
            return False
        order.assign_to(rider.rider_id)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        return True

    def assign_pending(self):
        """Attempt to assign every queued order.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in list(globalvar.get_value("pending_orders", [])):
            if self.assign(order):
                assigned += 1
        return assigned

    def order_records(self):
        """Return dictionaries describing all orders, oldest first."""
        return [order.to_dict() for order in globalvar.get_value("orders", [])]
