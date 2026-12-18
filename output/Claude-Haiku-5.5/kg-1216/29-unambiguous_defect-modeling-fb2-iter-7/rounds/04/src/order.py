"""Order management: creation, rider assignment, and bookkeeping."""

import logging

import config
import globalvar
from order_model import Order, manhattan, validate_coordinates
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

_planner = PathPlanner()


def _load_penalty():
    """Return the configured per-order load penalty used in assignment."""
    settings = globalvar.get_value("settings") or config.DEFAULT_SETTINGS
    return int(settings.get("load_penalty", config.DEFAULT_SETTINGS[
        "load_penalty"]))


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a penalty for each order the rider already carries. Lower scores win, so
    the strategy is distance-first with load balancing. Ties go to the
    rider that appears first in the rider list.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    penalty = _load_penalty()
    best = None
    best_score = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.restaurant)
        score = distance + penalty * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, tracks, assigns, and cancels orders.

    Attributes:
        nextOrderId: Identifier expected for the next created order.
        orders: All orders created in this session.
        planner: Path planner used to compute order distances.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.nextOrderId = 1
        self.orders = []
        self.planner = _planner

    def create_order(self, coords):
        """Create and register an order from four integer coordinates.

        Args:
            coords: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinates(coords)
        order = Order((values[0], values[1]), (values[2], values[3]))
        route = self.planner.plan(order.restaurant, order.customer)
        order.distance = self.planner.route_length(order.restaurant, route)
        self.orders.append(order)
        self.nextOrderId = order.id + 1
        logger.info("Created order %s: %s -> %s", order.id,
                    order.restaurant, order.customer)
        return order

    def assign(self, order, rider):
        """Assign an order to a rider by appending it to the rider's queue.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.

        Returns:
            The rider that received the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def cancel(self, order):
        """Remove an order that could not be assigned.

        Args:
            order: Order to remove from the manager.
        """
        if order in self.orders:
            self.orders.remove(order)
        logger.info("Cancelled order %s", order.id)

    def completed_orders(self):
        """Return all completed orders.

        Returns:
            List of orders whose status is ``"completed"``.
        """
        return [o for o in self.orders if o.status == "completed"]

    def active_orders(self):
        """Return all orders that have not yet been completed.

        Returns:
            List of orders not in the completed state.
        """
        return [o for o in self.orders if o.status != "completed"]

    def to_list(self):
        """Return all orders as JSON-serialisable dictionaries.

        Returns:
            List of order dictionaries.
        """
        return [order.to_dict() for order in self.orders]
