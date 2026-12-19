"""Order management: creation, rider selection and assignment."""

import logging

import config
import globalvar
from grid import Grid
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

_GRID = Grid()


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per assigned order. Lower scores win. Ties go to the lower
    rider ID. Using the penalty balances load across busy riders.

    Args:
        order: The :class:`Order` needing a rider.

    Returns:
        Rider: The chosen rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    penalty = int(config.SETTINGS["load_penalty"])
    pickup_x, pickup_y = order.res_pos
    best = None
    best_score = None
    for rider in riders:
        distance = abs(rider.x - pickup_x) + abs(rider.y - pickup_y)
        score = distance + len(rider.orders) * penalty
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self, planner=None):
        """Create an order manager.

        Args:
            planner: Optional :class:`PathPlanner` used to measure distances.
        """
        self.planner = planner if planner is not None else PathPlanner(_GRID)
        self.orders = []
        self.next_order_id = 1

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Validate coordinates and create an order.

        Args:
            restaurant_x: Restaurant X coordinate (0-800).
            restaurant_y: Restaurant Y coordinate (0-800).
            customer_x: Customer X coordinate (0-800).
            customer_y: Customer Y coordinate (0-800).

        Returns:
            Order: The new order with snapped locations and route distance.

        Raises:
            ValueError: If a coordinate is not an integer in range.
        """
        values = []
        for label, value in (
            ("restaurant_x", restaurant_x),
            ("restaurant_y", restaurant_y),
            ("customer_x", customer_x),
            ("customer_y", customer_y),
        ):
            try:
                number = int(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{label} must be an integer") from exc
            if not 0 <= number <= _GRID.map_width:
                raise ValueError(f"{label} must be between 0 and {_GRID.map_width}")
            values.append(number)

        order = Order((values[0], values[1]), (values[2], values[3]))
        route = self.planner.plan(order.res_pos, order.cus_pos)
        order.distance = self.planner.path_length(order.res_pos, route)
        self.orders.append(order)
        self.next_order_id = order.id + 1
        logger.info("Created order %s with distance %.1f", order.id, order.distance)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider.

        Args:
            order: The :class:`Order` to assign.

        Returns:
            Rider: The rider that received the order, or None if there are no
            riders.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def remove_order(self, order):
        """Remove an order from the manager, for example after a failed assignment."""
        if order in self.orders:
            self.orders.remove(order)

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [order for order in self.orders if order.status == "completed"]
