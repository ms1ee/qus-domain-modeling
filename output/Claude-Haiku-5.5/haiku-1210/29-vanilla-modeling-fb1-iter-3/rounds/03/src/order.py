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


def _distance_to_restaurant(rider, order):
    """Return the Euclidean distance from a rider to an order's restaurant.

    Args:
        rider (Rider): Candidate rider.
        order (Order): Order to be assigned.

    Returns:
        float: Distance in map units.
    """
    return math.sqrt(
        (rider.x - order.restaurant_x) ** 2
        + (rider.y - order.restaurant_y) ** 2
    )


def find_best_rider_for_order(order):
    """Select the closest rider for an order.

    Distance is the Euclidean distance from the rider's position to the
    restaurant. Riders with spare capacity (fewer than
    MAX_ORDERS_PER_RIDER orders) are preferred. Only when every rider is at
    capacity is the closest rider overall chosen, so that an order is never
    left unassigned while riders exist. Ties are broken by lower load, then
    by lower rider id.

    Args:
        order (Order): Order to be assigned.

    Returns:
        Rider: The chosen rider, or None only when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def _key(rider):
        return (
            _distance_to_restaurant(rider, order),
            len(rider.orders),
            rider.rider_id,
        )

    available = [
        rider for rider in riders
        if len(rider.orders) < config.MAX_ORDERS_PER_RIDER
    ]
    candidates = available if available else list(riders)
    best = min(candidates, key=_key)
    logger.debug(
        "Order %s best rider %s at distance %.2f",
        order.id,
        best.rider_id,
        _distance_to_restaurant(best, order),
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
