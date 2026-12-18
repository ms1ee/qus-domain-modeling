"""Order creation, assignment and the closest-rider selection algorithm."""

import logging
import math

import config
import globalvar
from grid_map import GridMap
from order_model import Order

logger = logging.getLogger(__name__)


def _now():
    """Return the current simulated tick.

    Returns:
        int: Simulated time from the global store.
    """
    value = globalvar.get_value("simulated_time")
    return int(value) if value is not None else 0


def find_best_rider_for_order(order):
    """Select the closest rider for an order.

    Distance is the Euclidean distance from the rider's position to the
    restaurant. Riders already at MAX_ORDERS_PER_RIDER are skipped. Ties are
    broken by lower load, then by lower rider id, to balance assignments.

    Args:
        order (Order): Order to be assigned.

    Returns:
        Rider | None: The chosen rider, or None if no rider can accept it.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = math.sqrt(
            (rider.x - order.restaurant_x) ** 2
            + (rider.y - order.restaurant_y) ** 2
        )
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    if best is not None:
        logger.debug(
            "Order %s best rider %s at distance %.2f",
            order.id,
            best.rider_id,
            best_key[0],
        )
    return best


class OrderManager:
    """Creates orders and keeps the global order lists up to date.

    Attributes:
        next_order_id (int): Identifier expected for the next created order.
    """

    def __init__(self):
        """Create an order manager."""
        self.next_order_id = 1
        self.grid_map = GridMap()

    def create_order(self, res_pos, cus_pos):
        """Create a pending order and register it globally.

        Args:
            res_pos (tuple[int, int]): Restaurant (x, y), range 0-800.
            cus_pos (tuple[int, int]): Customer (x, y), range 0-800.

        Returns:
            Order: The newly created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        order.start_time = _now()
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        self.next_order_id = order.id + 1
        logger.info("Created order %s", order.id)
        return order
