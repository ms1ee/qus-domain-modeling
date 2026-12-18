"""Order creation, intelligent rider assignment and dispatch."""

import logging

import config
import globalvar
from order_model import Order, manhattan, validate_coordinate
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    Strategy (distance-first with load balancing):
        * If no rider is idle, try to recruit a new one (when affordable).
        * Candidates are riders below RIDER_CAPACITY (all riders if none).
        * Score = Manhattan distance from rider to restaurant
          + LOAD_PENALTY * number of queued orders. The lowest score wins.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None when no rider exists and none can be
        recruited.
    """
    riders = globalvar.get_value("riders", [])
    if not any(not r.orders for r in riders):
        SystemManager().recruit_rider()
        riders = globalvar.get_value("riders", [])
    if not riders:
        return None

    candidates = [r for r in riders if len(r.orders) < config.RIDER_CAPACITY]
    if not candidates:
        candidates = list(riders)

    def score(rider):
        """Return the assignment cost of ``rider`` for ``order``."""
        distance = manhattan(rider.position(), order.res_pos)
        return distance + config.LOAD_PENALTY * len(rider.orders)

    return min(candidates, key=lambda r: (score(r), r.rider_id))


class OrderManager:
    """Creates, validates, dispatches and tracks orders."""

    def create_order(self, coords):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x,
        customer_y]``.

        Args:
            coords: Sequence of four integers in 0..800.

        Returns:
            A new Order with coordinates snapped to the grid.

        Raises:
            ValueError: If the sequence length or a value is invalid.
            TypeError: If a value is not an integer.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        values = [validate_coordinate(c) for c in coords]
        return Order((values[0], values[1]), (values[2], values[3]))

    def dispatch(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The Order to dispatch.

        Returns:
            Tuple (rider, new_rider_added) where new_rider_added is True if
            a rider was recruited for this order.

        Raises:
            RuntimeError: If no rider could be found or recruited.
        """
        before = len(globalvar.get_value("riders", []))
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available and funds are insufficient")
        order.assign_to(rider.rider_id)
        new_rider = len(globalvar.get_value("riders", [])) > before
        logger.info("Dispatched order %s to rider %s (new=%s)",
                    order.id, rider.rider_id, new_rider)
        return rider, new_rider

    @staticmethod
    def all_orders():
        """Return every order created so far."""
        return list(globalvar.get_value("orders", []))

    @classmethod
    def active_orders(cls):
        """Return orders that are not yet completed."""
        return [o for o in cls.all_orders() if o.status != "completed"]
