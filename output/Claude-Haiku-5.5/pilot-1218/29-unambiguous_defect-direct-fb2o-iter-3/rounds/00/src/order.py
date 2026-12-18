"""Order creation, coordinate normalisation and rider assignment."""

import logging

import globalvar
from order_model import Order
from path_planner import MAP_SIZE, PathPlanner

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first strategy.

    The cost of each rider is the street distance from the rider's current
    position to the restaurant plus a load penalty per already-assigned order.
    The lowest cost wins; ties go to the lower rider ID.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or None when no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    planner = PathPlanner()
    config = globalvar.get_value("config", {}) or {}
    penalty = int(config.get("load_penalty", 150))
    best = None
    best_cost = None
    for rider in riders:
        distance = planner.path_length((rider.x, rider.y), order.res_pos)
        cost = distance + penalty * len(rider.orders)
        if (best is None or cost < best_cost
                or (cost == best_cost and rider.rider_id < best.rider_id)):
            best = rider
            best_cost = cost
    return best


class OrderManager:
    """Handles order creation, assignment and removal."""

    @staticmethod
    def normalize(values):
        """Validate four input coordinates and snap them to grid lattice points.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Tuple ``(restaurant_pos, customer_pos)`` of lattice coordinates.

        Raises:
            ValueError: On wrong count, non-integer type or out-of-range values.
        """
        if len(values) != 4:
            raise ValueError("Exactly 4 coordinates are required")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("Coordinates must be integers")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Coordinate {value} is outside the 0-{MAP_SIZE} range")
        restaurant = (PathPlanner.snap(values[0]), PathPlanner.snap(values[1]))
        customer = (PathPlanner.snap(values[2]), PathPlanner.snap(values[3]))
        return restaurant, customer

    def create_order(self, values):
        """Create an order from user coordinates and register it globally.

        Args:
            values: Four integer coordinates.

        Returns:
            The newly created ``Order``.
        """
        restaurant, customer = self.normalize(values)
        order = Order(restaurant, customer)
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("Created order %d: %s -> %s", order.id, restaurant, customer)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None when no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider

    def discard(self, order):
        """Remove an order that could not be assigned."""
        orders = globalvar.get_value("orders", []) or []
        if order in orders:
            orders.remove(order)
        order.status = "rejected"

    @staticmethod
    def active_orders():
        """Return all orders that are not yet completed or rejected."""
        orders = globalvar.get_value("orders", []) or []
        return [o for o in orders if o.status not in ("completed", "rejected")]
