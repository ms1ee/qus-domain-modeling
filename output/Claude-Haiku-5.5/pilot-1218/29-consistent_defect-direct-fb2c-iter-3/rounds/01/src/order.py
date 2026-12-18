"""Order management: creation, rider selection, and dispatch."""

import logging
import math

from globalvar import get_value
from order_model import INPUT_MAX, INPUT_MIN, Order
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Choose the best rider for an order.

    The rider with the fewest active orders is preferred. Ties are broken
    by the Euclidean distance from the rider to the restaurant
    (sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)).

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = get_value("riders") or []
    if not riders:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider):
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        return (len(rider.active_orders()), distance, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders and dispatches pending orders to riders."""

    def __init__(self, system=None):
        """Create the manager.

        Args:
            system: Optional SystemManager used for recruitment decisions.
        """
        self.system = system or SystemManager()

    @staticmethod
    def _validate(value):
        """Ensure a coordinate is an integer within the accepted input range."""
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"coordinate must be an integer, got {value!r}")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(
                f"coordinate {value} outside allowed range {INPUT_MIN}-{INPUT_MAX}"
            )
        return value

    def create_order(self, res_x, res_y, cus_x, cus_y):
        """Create a pending order from user coordinates.

        Args:
            res_x: Restaurant x coordinate.
            res_y: Restaurant y coordinate.
            cus_x: Customer x coordinate.
            cus_y: Customer y coordinate.

        Returns:
            The created Order, already queued as pending.
        """
        values = [self._validate(v) for v in (res_x, res_y, cus_x, cus_y)]
        order = Order((values[0], values[1]), (values[2], values[3]))
        get_value("orders").append(order)
        get_value("pending_orders").append(order)
        logger.info("Order %s created: %s -> %s", order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self):
        """Return the list of orders waiting for a rider."""
        return list(get_value("pending_orders", []))

    def dispatch_pending(self):
        """Assign every pending order, recruiting riders when needed.

        Returns:
            List of tuples (order, rider, new_rider_added) for each order
            assigned during this call.
        """
        assignments = []
        pending = get_value("pending_orders")
        while pending:
            order = pending[0]
            new_rider = self.system.recruit_if_needed(len(pending))
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning("No rider available for order %s", order.id)
                break
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            pending.pop(0)
            logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
            assignments.append((order, rider, new_rider is not None))
        return assignments
