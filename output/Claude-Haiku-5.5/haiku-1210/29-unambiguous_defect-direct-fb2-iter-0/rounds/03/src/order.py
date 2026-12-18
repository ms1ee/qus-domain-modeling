"""Order management: creation, rider assignment and completion settlement."""

import logging

import globalvar
from order_model import (
    Order,
    STATUS_COMPLETED,
    STATUS_PENDING,
    validate_coordinate,
)

logger = logging.getLogger(__name__)

# Penalty per order already held by a rider, used for load balancing.
LOAD_PENALTY = 100


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty for each order the rider already holds (distance-first,
    with load balancing). Ties are broken by lower rider id.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_pos)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and settles orders."""

    def __init__(self):
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self):
        """Return the list of all orders created in this session."""
        return globalvar.get_value("orders", [])

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Validate raw coordinates and create a new order.

        Args:
            restaurant_x, restaurant_y: Restaurant input coordinates (0-800).
            customer_x, customer_y: Customer input coordinates (0-800).

        Returns:
            The newly created Order (stored in the global order list).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        res = (validate_coordinate(restaurant_x),
               validate_coordinate(restaurant_y))
        cus = (validate_coordinate(customer_x),
               validate_coordinate(customer_y))
        order = Order(res, cus, start_tick=globalvar.get_value("tick", 0))
        self.orders.append(order)
        logger.info("created order %d res=%s cus=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def settle_completed(self, fee):
        """Credit the delivery fee for newly completed orders.

        Args:
            fee: Amount added to system funds per completed order.

        Returns:
            Number of orders settled in this call.
        """
        count = 0
        for order in self.orders:
            if order.status == STATUS_COMPLETED and not order.settled:
                order.settled = True
                funds = globalvar.get_value("funds", 0)
                globalvar.set_value("funds", funds + int(fee))
                count += 1
                logger.info("order %d completed; fee %d credited",
                            order.id, fee)
        return count

    def pending_orders(self):
        """Return orders that have not been assigned to any rider."""
        return [o for o in self.orders if o.status == STATUS_PENDING]

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def all_orders(self):
        """Return all orders."""
        return list(self.orders)

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        return next((o for o in self.orders if o.id == order_id), None)
