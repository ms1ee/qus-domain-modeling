"""Order management: creation, rider assignment and dispatch lookups."""

import logging
import math

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Riders are ranked by the number of active orders (fewest first, so the
    order always goes to the least loaded rider), then by Euclidean distance
    from the rider to the restaurant, then by rider id for determinism.

    Args:
        order (Order): The order to be assigned.

    Returns:
        Rider or None: The selected rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rest_x, rest_y = order.res_pos

    def ranking(rider):
        """Build the sort key for a rider.

        Args:
            rider (Rider): Candidate rider.

        Returns:
            tuple: Sort key (load, distance, id).
        """
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        return (len(rider.active_orders()), distance, rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates, tracks and assigns orders.

    Attributes:
        orders (list[Order]): All orders ever created, in creation order.
        pending (list[Order]): Orders waiting for a rider.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create a new pending order.

        Args:
            res_pos (tuple[int, int]): Restaurant coordinate.
            cus_pos (tuple[int, int]): Customer coordinate.

        Returns:
            Order: The created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %s created", order.id)
        return order

    def assign(self, order):
        """Assign an order to the best available rider.

        Args:
            order (Order): Pending order to assign.

        Returns:
            Rider or None: The rider that received the order, or None if no
            rider is available (the order stays pending).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        return rider

    def pending_count(self):
        """Return the number of orders waiting for a rider.

        Returns:
            int: Pending order count.
        """
        return len(self.pending)

    def active_orders(self):
        """Return orders that have not been completed.

        Returns:
            list[Order]: Active orders.
        """
        return [order for order in self.orders if order.status != "completed"]

    def completed_orders(self):
        """Return completed orders.

        Returns:
            list[Order]: Completed orders.
        """
        return [order for order in self.orders if order.status == "completed"]
