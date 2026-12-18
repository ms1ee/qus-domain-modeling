"""Order assignment: best-rider selection and order management."""

import logging

import config
import globalvar
from order_model import Order, STATUS_COMPLETED, STATUS_PENDING
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Return the most suitable rider for an order.

    The score is the street distance from the rider to the restaurant plus a
    load penalty for every order the rider already carries. This favours the
    closest rider while balancing load among competing riders. Ties are
    broken by the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    penalty = config.SETTINGS["load_penalty"]
    for rider in riders:
        distance = PathPlanner.manhattan(rider.pos(), order.res_center)
        score = distance + len(rider.orders) * penalty
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos):
        """Create a new pending order and register it.

        Args:
            res_pos: Restaurant location ``[x, y]``.
            cus_pos: Customer location ``[x, y]``.

        Returns:
            The created Order.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order #%s created.", order.id)
        return order

    def assign(self, order, rider):
        """Assign an order to a rider by appending it to the rider's orders.

        Args:
            order: The order to assign.
            rider: The receiving Rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%s assigned to rider #%s.", order.id, rider.rider_id)

    def assign_pending(self):
        """Try to assign every pending order to its best rider.

        Returns:
            List of orders that were assigned during this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned = []
        remaining = []
        for order in pending:
            if order.status != STATUS_PENDING:
                continue
            rider = find_best_rider_for_order(order)
            if rider is None:
                remaining.append(order)
                continue
            self.assign(order, rider)
            assigned.append(order)
        pending[:] = remaining
        return assigned

    @staticmethod
    def pending_count():
        """Return the number of orders waiting for a rider."""
        return len(globalvar.get_value("pending_orders", []) or [])

    @staticmethod
    def completed_orders():
        """Return all orders that have been delivered."""
        orders = globalvar.get_value("orders", []) or []
        return [o for o in orders if o.status == STATUS_COMPLETED]
