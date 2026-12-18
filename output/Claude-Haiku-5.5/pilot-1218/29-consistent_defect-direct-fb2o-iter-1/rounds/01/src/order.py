"""Order management: validation, creation, rider selection, and assignment."""

import logging

import globalvar
from constants import INPUT_MAX, INPUT_MIN
from order_model import Order

logger = logging.getLogger(__name__)


def validate_order_coordinates(coords):
    """Validate the four order coordinates.

    Args:
        coords: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value lies outside the accepted input range.
    """
    if len(coords) != 4:
        raise ValueError("Expected 4 coordinates: restaurant x y and customer x y.")
    values = []
    for value in coords:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Coordinates must be integers.")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(f"Coordinate {value} is out of range "
                             f"{INPUT_MIN}-{INPUT_MAX}.")
        values.append(value)
    return values


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: the closest rider first, measured by Manhattan distance from the
    rider's current position to the restaurant (riders travel on streets, so
    Manhattan distance matches travel distance). Ties are broken by the fewest
    active orders, then by the lowest rider id.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    return min(riders, key=lambda rider: (
        rider.distance_to(order.res_pos),
        len(rider.active_orders()),
        rider.rider_id,
    ))


def assign_order(order):
    """Assign an order to the best available rider.

    Appends the order to the rider's order list, marks the order as assigned,
    and immediately synchronises the rider's state.

    Args:
        order: The Order to assign.

    Returns:
        The rider that received the order, or None if no rider exists.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        logger.warning("No rider available for order %s", order.id)
        return None
    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    rider.sync_assignments()
    logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
    return rider


class OrderManager:
    """Creates orders, triggers recruitment, and assigns them to riders."""

    def __init__(self, system):
        """Create the manager.

        Args:
            system: SystemManager used for recruitment decisions.
        """
        self._system = system

    def create_order(self, coords):
        """Validate coordinates and create a pending order.

        Args:
            coords: Sequence of four integers
                ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order (status ``pending``).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_order_coordinates(coords)
        order = Order((rx, ry), (cx, cy))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        return order

    def submit_order(self, coords):
        """Create an order, recruit a rider if needed, and assign it.

        Args:
            coords: Sequence of four integer coordinates.

        Returns:
            Tuple ``(order, rider, new_rider_added)`` where ``rider`` may be
            None if no rider could be obtained, and ``new_rider_added`` is a
            boolean.
        """
        order = self.create_order(coords)
        added = self._system.recruit_if_needed() > 0
        rider = assign_order(order)
        return order, rider, added

    def list_orders(self):
        """Return a copy of all orders in creation order."""
        return list(globalvar.get_value("orders", []) or [])
