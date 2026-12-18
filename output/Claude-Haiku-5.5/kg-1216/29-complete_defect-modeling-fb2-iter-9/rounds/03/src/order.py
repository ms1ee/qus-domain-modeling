"""Order assignment: closest-rider selection with load balancing."""

import logging

import globalvar
from order_model import Order

logger = logging.getLogger("dispatch.assignment")


def find_best_rider_for_order(order):
    """Select the rider best suited to take the given order.

    Each rider is scored by the Manhattan distance from its current position
    to the restaurant plus a penalty per active order. The lowest score wins,
    so the closest rider is preferred while the load stays balanced. Ties are
    broken by the lower rider ID.

    Args:
        order: Order whose restaurant cell is the pickup target.

    Returns:
        The chosen Rider, or None when no rider currently exists.
    """
    riders = globalvar.get_value("riders", []) or []
    cfg = globalvar.get_value("config")
    penalty = int(cfg["load_penalty"])
    rx, ry = order.restaurant_cell
    best = None
    best_score = None
    for rider in riders:
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        score = distance + len(rider.orders) * penalty
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


def assign_order(order):
    """Assign an order to the best rider and register it on that rider.

    Args:
        order: Order to assign.

    Returns:
        The rider that received the order, or None if no rider is available.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        return None
    order.assign_to(rider.rider_id)
    rider.orders.append(order)
    logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
    return rider


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and record it in the global order history.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        return order

    def dispatch(self, order):
        """Assign an order immediately, or queue it if no rider exists.

        Args:
            order: Order to dispatch.

        Returns:
            The assigned Rider, or None if the order was queued as pending.
        """
        rider = assign_order(order)
        if rider is None:
            globalvar.get_value("pending_orders").append(order)
            logger.warning("No rider available; order #%d queued", order.id)
        return rider

    def assign_pending(self):
        """Try to assign every queued order.

        Returns:
            List of riders that received a previously pending order.
        """
        pending = globalvar.get_value("pending_orders")
        assigned = []
        for order in list(pending):
            rider = assign_order(order)
            if rider is not None:
                pending.remove(order)
                assigned.append(rider)
        return assigned

    @property
    def pending_count(self):
        """Number of orders waiting for a rider."""
        return len(globalvar.get_value("pending_orders", []))

    def find_order(self, order_id):
        """Return the order with the given ID, or None."""
        for order in globalvar.get_value("orders", []):
            if order.id == order_id:
                return order
        return None
