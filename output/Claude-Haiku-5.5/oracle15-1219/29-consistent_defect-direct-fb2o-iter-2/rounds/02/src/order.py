"""Order management: creation, validation, assignment and dispatch."""

import logging
import math

import globalvar
from order_model import STATUS_PENDING, Order
from settings import COORD_MAX, COORD_MIN

logger = logging.getLogger(__name__)


class OrderError(ValueError):
    """Raised when an order cannot be created from the given input."""


def find_best_rider_for_order(order):
    """Choose the best rider for ``order``.

    The rider with the fewest active orders is preferred; ties are broken by
    the Euclidean distance ``sqrt((rx - ox)^2 + (ry - oy)^2)`` between the
    rider and the restaurant, then by rider ID.

    Args:
        order: The Order to assign.

    Returns:
        Rider or None: The chosen rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    ox, oy = order.res_pos

    def key(rider):
        distance = math.sqrt((rider.x - ox) ** 2 + (rider.y - oy) ** 2)
        return (rider.active_order_count(), distance, rider.rider_id)

    return min(riders, key=key)


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self, system):
        """Create the manager.

        Args:
            system: The SystemManager used for recruitment decisions.
        """
        self.system = system

    @staticmethod
    def validate_coordinates(values):
        """Validate the four order coordinates.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            list[int]: The validated integers.

        Raises:
            OrderError: On wrong length, non-integer or out-of-range values.
        """
        if values is None or len(values) != 4:
            raise OrderError("an order needs exactly four coordinates")
        checked = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise OrderError("coordinates must be integers, got %r" % (value,))
            if not COORD_MIN <= value <= COORD_MAX:
                raise OrderError("coordinate %d outside range %d-%d"
                                 % (value, COORD_MIN, COORD_MAX))
            checked.append(value)
        return checked

    def create_order(self, coords):
        """Create and register an order from four integer coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Order: The new pending order.
        """
        rx, ry, cx, cy = self.validate_coordinates(coords)
        order = Order((rx, ry), (cx, cy))
        globalvar.get_value("orders", []).append(order)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self):
        """Return orders not yet assigned to any rider."""
        return [o for o in globalvar.get_value("orders", []) if o.status == STATUS_PENDING]

    def assign_order(self, order):
        """Assign ``order`` to the best rider.

        Returns:
            Rider or None: The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        return rider

    def dispatch_pending(self):
        """Recruit if needed, then assign every pending order.

        Returns:
            list[Order]: Orders that were assigned during this call.
        """
        pending = self.pending_orders()
        if not pending:
            return []
        self.system.maybe_recruit()
        assigned = []
        for order in pending:
            if self.assign_order(order) is not None:
                assigned.append(order)
        return assigned

    def get_orders(self):
        """Return a copy of the order list."""
        return list(globalvar.get_value("orders", []))
