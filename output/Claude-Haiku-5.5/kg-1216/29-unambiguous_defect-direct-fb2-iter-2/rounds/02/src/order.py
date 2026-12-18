"""Order assignment: rider selection, recruitment and order submission."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import manhattan
from system import SystemManager

logger = logging.getLogger(__name__)


class NoRiderAvailableError(RuntimeError):
    """Raised when no rider can take an order and none can be recruited."""


def _pick_candidate(order):
    """Return the best existing rider for an order, or None.

    The score is distance-first: the Manhattan distance from the rider to
    the restaurant plus LOAD_PENALTY per already-assigned order, which
    balances load among riders at similar distances.
    """
    best_rider = None
    best_score = None
    for rider in globalvar.get_value("riders", []):
        load = len(rider.orders)
        if load >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + config.LOAD_PENALTY * load
        if (best_score is None or score < best_score or
                (score == best_score and rider.rider_id < best_rider.rider_id)):
            best_rider = rider
            best_score = score
    return best_rider


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    Strategy: choose the rider with the smallest distance to the restaurant,
    penalised by current load to balance work. If no rider can accept the
    order, a new rider is recruited when funds allow.

    Args:
        order: The Order to be assigned. It is not modified here; the caller
            appends it to rider.orders and calls order.assign_to().

    Returns:
        The selected Rider.

    Raises:
        NoRiderAvailableError: If no rider is available and recruitment fails.
    """
    rider = _pick_candidate(order)
    if rider is None:
        logger.info("No available rider; attempting recruitment")
        if SystemManager().recruit_rider() is not None:
            rider = _pick_candidate(order)
    if rider is None:
        raise NoRiderAvailableError(
            "no rider is available and no new rider could be recruited")
    return rider


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self, system_manager=None):
        """Create the manager.

        Args:
            system_manager: Optional SystemManager instance to use.
        """
        self.system = system_manager or SystemManager()

    @staticmethod
    def split_coordinates(coords):
        """Split [rx, ry, cx, cy] into two (x, y) tuples with validation.

        Raises:
            ValueError: If the list does not contain four valid integers.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        return restaurant, customer

    def submit_order(self, coords):
        """Create an order, assign it to a rider and register it.

        Args:
            coords: [restaurant_x, restaurant_y, customer_x, customer_y],
                integers in 0-800.

        Returns:
            Dict with keys "order" (Order), "rider" (Rider) and
            "new_rider" (bool, True if a rider was recruited for this order).

        Raises:
            ValueError: If the coordinates are invalid.
            NoRiderAvailableError: If no rider can take the order.
        """
        restaurant, customer = self.split_coordinates(coords)
        order = Order(restaurant, customer)
        riders = globalvar.get_value("riders", [])
        count_before = len(riders)
        rider = find_best_rider_for_order(order)
        new_rider = len(riders) > count_before
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        globalvar.get_value("orders", []).append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    @staticmethod
    def all_orders():
        """Return a copy of the list of all orders in this session."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self):
        """Return orders that have not yet been completed."""
        return [order for order in self.all_orders() if order.is_active()]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [order for order in self.all_orders() if not order.is_active()]
