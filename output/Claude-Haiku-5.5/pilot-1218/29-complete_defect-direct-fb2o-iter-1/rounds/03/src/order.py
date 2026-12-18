"""Order assignment: best-rider selection and order lifecycle management."""

import logging

import globalvar
from grid import manhattan, validate_coordinate
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order

logger = logging.getLogger(__name__)

# Each already-queued order adds this many units to a rider's score,
# so work is spread across riders (load balancing).
LOAD_PENALTY = 200


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    Score = distance from rider to restaurant + LOAD_PENALTY * queued orders.
    The lowest score wins; ties go to the lower rider id.

    Args:
        order: The Order to be assigned.

    Returns:
        The best Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and settles orders.

    Pending orders are kept in a dedicated list so that retries on every
    tick stay cheap even after a long run with a large order history.
    """

    def __init__(self, late_ticks=60):
        """Create the manager.

        Args:
            late_ticks: Deliveries taking longer than this are marked late.
        """
        self.late_ticks = int(late_ticks)
        self._pending = []
        self._unsettled = []
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def all_orders(self):
        """Every order created in this session, oldest first."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_x, res_y, cus_x, cus_y):
        """Validate coordinates and create a pending order.

        Raises:
            ValidationError: If any coordinate is invalid.
        """
        validate_coordinate(res_x, "restaurant_x")
        validate_coordinate(res_y, "restaurant_y")
        validate_coordinate(cus_x, "customer_x")
        validate_coordinate(cus_y, "customer_y")
        order = Order((res_x, res_y), (cus_x, cus_y))
        self.all_orders.append(order)
        self._pending.append(order)
        self._unsettled.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def pending_orders(self):
        """Return a copy of the list of orders waiting for a rider."""
        return list(self._pending)

    def assign_order(self, order):
        """Assign a pending order to the best rider.

        Returns:
            The rider that received the order, or None if the order is not
            pending or no rider is available.
        """
        if order.status != STATUS_PENDING:
            return None
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        self._pending.remove(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def retry_pending(self):
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assigned = []
        for order in list(self._pending):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def settle_completed(self):
        """Process newly completed orders exactly once.

        Returns:
            List of orders completed since the last call. Each has ``late``
            set according to the late threshold.
        """
        newly = []
        remaining = []
        for order in self._unsettled:
            if order.status == STATUS_COMPLETED:
                order.settled = True
                order.late = (order.time_taken or 0) > self.late_ticks
                newly.append(order)
            else:
                remaining.append(order)
        self._unsettled = remaining
        return newly
