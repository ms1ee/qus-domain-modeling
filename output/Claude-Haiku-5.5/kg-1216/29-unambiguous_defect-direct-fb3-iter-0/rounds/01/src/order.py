"""Order management: validation, creation, rider matching and dispatch."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def validate_coordinates(values):
    """Validate the four integer coordinates of an order.

    Args:
        values: Sequence of four values ``[rx, ry, cx, cy]``.

    Returns:
        List of four validated ``int`` values.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a value
            lies outside 0-800.
    """
    if len(values) != 4:
        raise ValueError("an order needs exactly 4 coordinates: "
                         "restaurant_x restaurant_y customer_x customer_y")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(f"coordinate {value} is out of range "
                             f"{config.COORD_MIN}-{config.COORD_MAX}")
        result.append(value)
    return result


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The primary criterion is the distance from the rider to the restaurant.
    Each order already held by a rider adds a load penalty, so work is spread
    across riders. Riders with spare capacity are preferred; if every rider is
    full, the best rider overall is returned.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider.

    Raises:
        LookupError: If no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        raise LookupError("no riders available")
    candidates = [r for r in riders if r.is_available()] or list(riders)

    def score(rider):
        distance = PathPlanner.manhattan((rider.x, rider.y), order.res_pos)
        load = len(rider.orders)
        return (distance + load * config.LOAD_PENALTY, load, rider.rider_id)

    return min(candidates, key=score)


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    Args:
        system: SystemManager used to recruit riders when capacity runs short.
    """

    def __init__(self, system):
        self.system = system

    def create_order(self, coords):
        """Create and register an order from four integer coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates(list(coords))
        order = Order((rx, ry), (cx, cy))
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %s", order.id)
        return order

    def dispatch(self, coords):
        """Create an order, recruit if needed, and assign it to the best rider.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Tuple ``(order, rider, recruited)`` where ``recruited`` is True when a
            new rider was hired for this order.

        Raises:
            ValueError, LookupError, RuntimeError: On invalid input or when no
                rider can serve the order. The order is removed on failure.
        """
        order = self.create_order(coords)
        try:
            recruited = self.system.maybe_recruit()
            rider = find_best_rider_for_order(order)
            order.assign_to(rider.rider_id)
        except Exception:
            orders = globalvar.get_value("orders", [])
            if order in orders:
                orders.remove(order)
            raise
        return order, rider, recruited

    @staticmethod
    def all_orders():
        """Return every order created so far."""
        return list(globalvar.get_value("orders", []) or [])

    def active_orders(self):
        """Return orders that have not yet been completed."""
        return [o for o in self.all_orders() if o.status != "completed"]
