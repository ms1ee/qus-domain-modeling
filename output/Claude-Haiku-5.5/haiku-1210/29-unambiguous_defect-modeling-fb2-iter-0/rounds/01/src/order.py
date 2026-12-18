"""Order management: creation, rider selection, and dispatch."""

import logging

import globalvar
from order_model import Order, STATUS_CANCELLED, validate_coordinate_list
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150


def find_best_rider_for_order(order):
    """Select the best rider for ``order`` using a distance-first score.

    Score = Manhattan distance from the rider's current position to the
    restaurant, plus a load penalty per already-assigned order. Lower scores
    win; ties go to the lower rider id.

    Args:
        order: The :class:`Order` needing a rider.

    Returns:
        The selected :class:`Rider`, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_score = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position(), order.restaurant_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, dispatches them to riders, and tracks history."""

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.order_counter = 0

    def create_order(self, coordinates):
        """Create and store an order from ``[rx, ry, cx, cy]``.

        Args:
            coordinates: Sequence of four integers in 0-800.

        Returns:
            The created :class:`Order`.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinate_list(coordinates)
        order = Order((values[0], values[1]), (values[2], values[3]))
        self.orders.append(order)
        self.order_counter += 1
        return order

    def dispatch(self, order, system=None):
        """Assign ``order`` to the best available rider.

        If no rider is idle and the system can recruit, a new rider is hired
        first. The order is then appended to the chosen rider's order list.

        Args:
            order: The order to assign.
            system: Optional :class:`SystemManager` used for recruitment.

        Returns:
            The assigned :class:`Rider`, or None if no rider could be found.
        """
        riders = globalvar.get_value("riders") or []
        if (
            system is not None
            and not any(rider.is_idle() for rider in riders)
            and system.can_recruit()
        ):
            system.recruit_rider()

        rider = find_best_rider_for_order(order)
        if rider is None:
            order.cancel()
            logger.warning("No rider available for order #%d", order.id)
            return None

        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def completed_orders(self):
        """Return all completed orders in creation order."""
        return [order for order in self.orders if order.status == "completed"]
