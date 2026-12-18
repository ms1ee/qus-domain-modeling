"""Order assignment: rider selection and order lifecycle helpers."""

import logging

import globalvar
from config import MAP_SIZE, SETTINGS
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the estimated street distance from the rider to the
    restaurant plus a load penalty per already-assigned order. The lowest
    score wins (distance-first with load balancing); ties go to the lower
    rider ID.

    Args:
        order (Order): The order needing a rider.

    Returns:
        Rider: The selected rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders")
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.estimate_distance(rider.position, order.res_pos)
        score = distance + SETTINGS["load_penalty"] * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    @staticmethod
    def validate_coordinates(values):
        """Validate four order coordinates.

        Args:
            values (list | tuple): [restaurant_x, restaurant_y, customer_x,
                customer_y].

        Returns:
            list[int]: The validated integer coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if not isinstance(values, (list, tuple)) or len(values) != 4:
            raise ValueError("Exactly four coordinates are required")
        result = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"Coordinate {value!r} is not an integer")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}"
                )
            result.append(value)
        return result

    @classmethod
    def create_order(cls, coords):
        """Create an order from validated coordinates.

        Args:
            coords (list | tuple): [restaurant_x, restaurant_y, customer_x,
                customer_y].

        Returns:
            Order: A new order with snapped grid coordinates.
        """
        values = cls.validate_coordinates(coords)
        order = Order((values[0], values[1]), (values[2], values[3]))
        logger.info("Created order %d", order.id)
        return order

    @staticmethod
    def assign_order(order, rider):
        """Assign an order to a rider.

        Appends the order to ``rider.orders``, records the rider ID on the
        order, computes the street distance and registers the order globally.

        Args:
            order (Order): Order to assign.
            rider (Rider): Receiving rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        order.distance = len(PathPlanner.plan(order.res_pos, order.cus_pos))
        orders = globalvar.get_value("orders")
        if order not in orders:
            orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    @staticmethod
    def completed_orders():
        """Return all orders that have been delivered.

        Returns:
            list[Order]: Completed orders in creation order.
        """
        return [
            order for order in globalvar.get_value("orders")
            if order.status == STATUS_COMPLETED
        ]
