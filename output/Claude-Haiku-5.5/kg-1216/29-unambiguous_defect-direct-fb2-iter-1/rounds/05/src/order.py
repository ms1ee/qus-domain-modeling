"""Order management: creation, assignment, cancellation and rider selection."""

import logging

import config
import globalvar
from order_model import ORDER_COMPLETED, Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

_planner = PathPlanner()


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty for each order the rider already holds. The lowest score
    wins, with rider ID as tie-breaker. Riders already at the maximum number of
    active orders are excluded.

    Args:
        order (Order): The order needing a rider.

    Returns:
        Rider: The selected rider, or None if no rider is eligible.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= config.MAX_ACTIVE_ORDERS:
            continue
        distance = _manhattan(rider.position, order.res_pos)
        score = distance + config.LOAD_PENALTY * load
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks food delivery orders."""

    def __init__(self, planner=None):
        """Create the manager.

        Args:
            planner (PathPlanner | None): Planner used for distance calculation.
        """
        self.planner = planner or _planner

    @staticmethod
    def _validate_coordinate(name, value):
        """Validate that a coordinate is an integer within 0-800.

        Raises:
            ValueError: If the value is not an in-range integer.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(f"{name} must be within "
                             f"{config.COORD_MIN}-{config.COORD_MAX}, got {value}")
        return value

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Validate input coordinates, create an order and store it in history.

        Args:
            restaurant_x (int): Restaurant X coordinate (0-800).
            restaurant_y (int): Restaurant Y coordinate (0-800).
            customer_x (int): Customer X coordinate (0-800).
            customer_y (int): Customer Y coordinate (0-800).

        Returns:
            Order: The newly created order (positions snapped to grid centres).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx = self._validate_coordinate("restaurant_x", restaurant_x)
        ry = self._validate_coordinate("restaurant_y", restaurant_y)
        cx = self._validate_coordinate("customer_x", customer_x)
        cy = self._validate_coordinate("customer_y", customer_y)
        order = Order((rx, ry), (cx, cy))
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order, rider):
        """Assign an order to a rider.

        Computes the restaurant-to-customer distance, records the assignment on
        the order and appends the order to the rider's order list.

        Args:
            order (Order): The order to assign.
            rider (Rider): The selected rider.

        Returns:
            int: Restaurant-to-customer distance in units.
        """
        order.distance = self.planner.route_length(order.res_pos, order.cus_pos)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return order.distance

    def cancel_order(self, order):
        """Remove an order from history (used when no rider can serve it).

        Args:
            order (Order): The order to remove.
        """
        history = globalvar.get_value("orders", [])
        if order in history:
            history.remove(order)
        logger.info("Order %d cancelled", order.id)

    @staticmethod
    def active_orders():
        """Return all orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders", []) if o.status != ORDER_COMPLETED]

    @staticmethod
    def completed_orders():
        """Return all completed orders."""
        return [o for o in globalvar.get_value("orders", []) if o.status == ORDER_COMPLETED]
