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
    """Select the most suitable rider for ``order`` (distance-first).

    Candidates are riders that still have capacity for another order. The
    primary criterion is the Manhattan distance from the rider's current
    position to the restaurant. Ties are broken by the smaller number of
    assigned orders (load balancing), then by the lower rider ID.

    Args:
        order: The :class:`order_model.Order` to be assigned.

    Returns:
        The chosen :class:`rider.Rider`, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders", []) or []
    config = globalvar.get_value("config", {}) or {}
    max_orders = int(config.get("max_orders_per_rider", DEFAULT_MAX_ORDERS_PER_RIDER))

    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best
