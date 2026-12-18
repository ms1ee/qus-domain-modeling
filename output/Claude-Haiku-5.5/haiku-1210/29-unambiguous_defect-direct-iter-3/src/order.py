"""Order assignment: best-rider selection and order lifecycle orchestration."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

_PLANNER = PathPlanner()


def _is_idle(rider):
    """Return True if the rider has no state activity and no orders."""
    return rider.state == config.STATE_IDLE and not rider.orders


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    Scoring is distance-first: the score is the street distance from the
    rider's current position to the restaurant plus a load penalty for each
    order the rider already carries. The lowest score wins; ties are broken
    by rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        Rider | None: The chosen rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = _PLANNER.distance(rider.position, order.res_pos)
        score = distance + config.LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    Attributes:
        recruiter: Optional callable returning a new Rider or None. It is
            called when no rider is idle, to add capacity when funds allow.
    """

    def __init__(self, recruiter=None):
        """Create the manager.

        Args:
            recruiter: Optional zero-argument callable that recruits a rider.
        """
        self._recruiter = recruiter

    @staticmethod
    def validate_coordinates(coords):
        """Validate the four order coordinates.

        Args:
            coords: Sequence [restaurant_x, restaurant_y, customer_x,
                customer_y].

        Returns:
            list[int]: The validated integers.

        Raises:
            TypeError: If a value is not an integer.
            ValueError: If the count is wrong or a value is out of range.
        """
        if coords is None or len(coords) != 4:
            raise ValueError("exactly 4 coordinates are required")
        result = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"coordinate {value!r} is not an integer")
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} outside range 0-{config.MAP_SIZE}")
            result.append(value)
        return result

    def create_order(self, coords):
        """Create an order from validated coordinates and register it.

        Args:
            coords: Sequence [restaurant_x, restaurant_y, customer_x,
                customer_y].

        Returns:
            Order: The newly created order.
        """
        rx, ry, cx, cy = self.validate_coordinates(coords)
        order = Order((rx, ry), (cx, cy))
        globalvar.get_value("orders").append(order)
        return order

    def assign(self, order):
        """Assign an order to the best rider, recruiting if none is idle.

        Args:
            order: The Order to assign.

        Returns:
            tuple[Rider, bool]: The assigned rider and whether a new rider
            was recruited for this order.

        Raises:
            RuntimeError: If no rider is available.
        """
        added = False
        riders = globalvar.get_value("riders") or []
        if not any(_is_idle(r) for r in riders) and self._recruiter:
            if self._recruiter() is not None:
                added = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider is available to take this order")
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id,
                    rider.rider_id)
        return rider, added

    def submit(self, coords):
        """Create and assign an order in one step.

        Args:
            coords: Sequence [restaurant_x, restaurant_y, customer_x,
                customer_y].

        Returns:
            tuple[Order, Rider, bool]: Order, assigned rider, and whether a
            new rider was recruited.
        """
        order = self.create_order(coords)
        try:
            rider, added = self.assign(order)
        except Exception:
            globalvar.get_value("orders").remove(order)
            raise
        return order, rider, added

    @staticmethod
    def all_orders():
        """Return every order created so far."""
        return list(globalvar.get_value("orders") or [])

    def completed_orders(self):
        """Return all completed orders."""
        return [o for o in self.all_orders() if o.status == "completed"]
