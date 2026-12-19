"""Order creation, distance-first rider assignment and order bookkeeping."""

import logging

import globalvar
from config import DEFAULT_CONFIG
from order_model import Order
from path_planner import MAP_SIZE, manhattan
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def _active_config():
    """Return the active configuration dictionary."""
    system = globalvar.get_value("system")
    if system is not None:
        return system.config
    return DEFAULT_CONFIG


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first strategy.

    The score of each eligible rider is the Manhattan distance to the
    restaurant plus a load penalty per already-assigned order, which balances
    load among nearby riders. If no rider is idle and recruitment is possible,
    a new rider is recruited first.

    Args:
        order: The Order that needs a rider.

    Returns:
        Rider or None: The chosen rider, or None if no rider can serve it.
    """
    config = _active_config()
    system = globalvar.get_value("system")
    riders = globalvar.get_value("riders") or []

    has_idle = any(r.state == IDLE and not r.orders for r in riders)
    if not has_idle and system is not None and system.can_recruit():
        system.recruit_rider()
        riders = globalvar.get_value("riders") or []

    max_load = int(config["max_orders_per_rider"])
    penalty = int(config["load_penalty"])
    candidates = [r for r in riders if len(r.orders) < max_load]
    if not candidates:
        logger.warning("No rider available for order %s.", order.id)
        return None

    def score(rider):
        """Return the assignment cost of ``rider`` for ``order``."""
        distance = manhattan((rider.x, rider.y), order.res_pos)
        return distance + penalty * len(rider.orders)

    best = min(candidates, key=score)
    return best


def validate_coordinates(values):
    """Validate four raw coordinates.

    Args:
        values: Iterable of four values convertible to int.

    Returns:
        list[int]: The validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside 0..800.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError("Exactly four coordinates are required.")
    result = []
    for value in values:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Coordinate '{value}' is not an integer.") from exc
        if not 0 <= number <= MAP_SIZE:
            raise ValueError(f"Coordinate {number} is out of range 0-{MAP_SIZE}.")
        result.append(number)
    return result


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self):
        """Create an order manager with a zeroed creation counter."""
        self.order_id_counter = 0

    @property
    def orders(self):
        """All orders created in this session."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Validate coordinates and create a new order.

        Args:
            restaurant_x: Restaurant X coordinate (0-800).
            restaurant_y: Restaurant Y coordinate (0-800).
            customer_x: Customer X coordinate (0-800).
            customer_y: Customer Y coordinate (0-800).

        Returns:
            Order: The created order, already stored in the order list.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates(
            [restaurant_x, restaurant_y, customer_x, customer_y])
        order = Order((rx, ry), (cx, cy))
        self.orders.append(order)
        self.order_id_counter += 1
        logger.info("Order %s created: restaurant %s, customer %s.",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider.

        The rider's order list receives the order; the rider accepts it on
        its next tick.

        Args:
            order: Order to assign.

        Returns:
            Rider or None: The assigned rider, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "waiting"
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s.", order.id, rider.rider_id)
        return rider

    def completed_orders(self):
        """Return all orders whose status is "completed"."""
        return [o for o in self.orders if o.status == "completed"]
