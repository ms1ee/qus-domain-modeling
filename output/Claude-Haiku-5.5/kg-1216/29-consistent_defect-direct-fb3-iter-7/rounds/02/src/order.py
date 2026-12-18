"""Order assignment, dispatching and completion handling."""

import logging
import math

import globalvar
from order_model import Order
from path_planner import COORD_MAX_INPUT, COORD_MIN

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    The rider with the fewest active orders is preferred. Ties are broken
    by Euclidean distance from the rider to the restaurant:
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The chosen ``Rider``, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        key = (rider.active_order_count(), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self, system) -> None:
        """Create the manager.

        Args:
            system: The ``SystemManager`` used for rider recruitment.
        """
        self.system = system

    @staticmethod
    def validate_coordinates(coords) -> list:
        """Validate four integer coordinates.

        Args:
            coords: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The coordinates as a list of ints.

        Raises:
            ValueError: If the format or range is invalid.
        """
        if len(coords) != 4:
            raise ValueError("exactly four coordinates are required")
        values = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"'{value}' is not an integer")
            if not COORD_MIN <= value <= COORD_MAX_INPUT:
                raise ValueError(f"coordinate {value} is outside the range "
                                 f"{COORD_MIN}-{COORD_MAX_INPUT}")
            values.append(value)
        return values

    def create_order(self, coords) -> Order:
        """Create an order from four validated coordinates and store it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The created ``Order`` in the pending state.
        """
        values = self.validate_coordinates(coords)
        order = Order((values[0], values[1]), (values[2], values[3]))
        globalvar.get_value("orders").append(order)
        logger.info("Order #%s created", order.id)
        return order

    def pending_orders(self) -> list:
        """Return orders waiting for a rider."""
        return [order for order in globalvar.get_value("orders")
                if order.status == "pending"]

    def assign_order(self, order):
        """Assign an order to the best rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return rider

    def dispatch_pending(self) -> list:
        """Recruit if needed and assign all pending orders.

        Returns:
            List of ``(order, rider)`` pairs that were assigned.
        """
        pending = self.pending_orders()
        if not pending:
            return []
        self.system.recruit_if_needed(len(pending))
        assigned = []
        for order in pending:
            rider = self.assign_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned

    def submit_order(self, coords) -> dict:
        """Create and dispatch a new order (the ``start`` command flow).

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dictionary with keys ``order`` (Order), ``rider`` (Rider or None)
            and ``new_rider`` (bool, True if a rider was recruited).
        """
        order = self.create_order(coords)
        riders_before = len(globalvar.get_value("riders"))
        self.dispatch_pending()
        new_rider = len(globalvar.get_value("riders")) > riders_before
        rider = self.system.find_rider(order.rider_id) if order.rider_id is not None else None
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def all_orders(self) -> list:
        """Return every order in creation order."""
        return list(globalvar.get_value("orders"))

    def active_orders(self) -> list:
        """Return orders that have not been completed."""
        return [order for order in globalvar.get_value("orders") if order.is_active()]

    def completed_orders(self) -> list:
        """Return completed orders (delivery history)."""
        return [order for order in globalvar.get_value("orders") if not order.is_active()]
