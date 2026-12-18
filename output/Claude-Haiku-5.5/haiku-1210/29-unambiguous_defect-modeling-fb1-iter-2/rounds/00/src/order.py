"""Order management: creation, rider assignment and completion bookkeeping."""

import logging

import globalvar
from geo import is_valid_coordinate, manhattan, snap_to_intersection
from order_model import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    Order,
)

logger = logging.getLogger(__name__)

LOAD_PENALTY = 400
DEFAULT_MAX_ORDERS_PER_RIDER = 3


class OrderManager:
    """Creates orders and keeps the full order history."""

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, coords, tick=0):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Coordinates are validated (integers in 0-800) and snapped to the
        nearest street intersection for routing.

        Args:
            coords: Sequence of four integers.
            tick: Simulated tick at which the order is created.

        Returns:
            The newly created :class:`order_model.Order`.

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        if len(coords) != 4:
            raise ValueError("An order requires exactly four coordinates.")
        for value in coords:
            if not is_valid_coordinate(value):
                raise ValueError(f"Coordinate {value} is outside the range 0-800.")
        res = (snap_to_intersection(coords[0]), snap_to_intersection(coords[1]))
        cus = (snap_to_intersection(coords[2]), snap_to_intersection(coords[3]))
        order = Order(res, cus, start_time=tick)
        self.orders.append(order)
        logger.info("created order %s: restaurant %s customer %s", order.id, res, cus)
        return order

    def active_orders(self):
        """Return orders that are neither completed nor cancelled."""
        return [
            o for o in self.orders
            if o.status not in (STATUS_COMPLETED, STATUS_CANCELLED)
        ]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def find_by_id(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    The cost of a rider is the Manhattan distance to the restaurant plus a
    load penalty per already-assigned order. Distance is the primary factor,
    while the penalty balances load across riders. Riders already holding the
    maximum number of orders are skipped. Ties go to the lower rider ID.

    Args:
        order: The :class:`order_model.Order` to be assigned.

    Returns:
        The chosen :class:`rider.Rider`, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders", [])
    config = globalvar.get_value("config", {}) or {}
    max_orders = int(config.get("max_orders_per_rider", DEFAULT_MAX_ORDERS_PER_RIDER))

    best = None
    best_cost = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = manhattan(rider.position, order.res_pos)
        cost = distance + LOAD_PENALTY * len(rider.orders)
        if (
            best is None
            or cost < best_cost
            or (cost == best_cost and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_cost = cost
    return best
