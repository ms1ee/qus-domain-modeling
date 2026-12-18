"""Order creation, validation, and assignment.

``find_best_rider_for_order`` selects the rider with the smallest combined
score of travel distance to the restaurant and a load penalty per active
order, which balances load across riders. ``OrderManager`` ties creation,
recruitment, and assignment together.
"""

import logging

import config
from globalvar import get_value, set_value
from order_model import Order
from path_planner import PathPlanner
from rider import Rider  # noqa: F401  (imported for type reference)

logger = logging.getLogger(__name__)


class NoRiderAvailableError(Exception):
    """Raised when no rider can take an order and none can be recruited."""


def validate_coordinates(values):
    """Validate four integer coordinates ``[rx, ry, cx, cy]``.

    Args:
        values: Sequence of four values.

    Returns:
        tuple: Four validated ints.

    Raises:
        ValueError: If the count, type, or range is invalid.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError(f"expected 4 coordinates, got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range "
                f"{config.COORD_MIN}-{config.COORD_MAX}")
        result.append(value)
    return tuple(result)


def find_best_rider_for_order(order):
    """Return the most suitable rider for an order, or None.

    Riders at their order capacity are skipped. The score is the Manhattan
    distance from the rider to the restaurant plus a load penalty per order
    already assigned. The lowest score wins; ties go to the lower rider id.

    Args:
        order: The :class:`order_model.Order` to be assigned.

    Returns:
        Rider | None: The chosen rider, or None if no rider has capacity.
    """
    best = None
    best_key = None
    for rider in get_value("riders", []) or []:
        if len(rider.orders) >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        key = (distance + config.LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns, and tracks delivery orders.

    Args:
        system: The :class:`system.SystemManager` used for recruitment.
    """

    def __init__(self, system):
        self._system = system
        if get_value("orders") is None:
            set_value("orders", [])

    @property
    def orders(self):
        """Return the list of all orders ever created."""
        return get_value("orders", [])

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def create_order(self, coords):
        """Validate coordinates, snap them to the grid, and register an order.

        Args:
            coords: Four integers ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` in the range 0-800.

        Returns:
            Order: The newly created order.
        """
        raw = validate_coordinates(coords)
        res = (PathPlanner.snap_to_node(raw[0]), PathPlanner.snap_to_node(raw[1]))
        cus = (PathPlanner.snap_to_node(raw[2]), PathPlanner.snap_to_node(raw[3]))
        order = Order(res, cus)
        order.raw_input = raw
        self.orders.append(order)
        logger.info("Created order #%d restaurant=%s customer=%s",
                    order.id, res, cus)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider, recruiting one if needed.

        Recruitment happens when no rider has capacity, or when the best rider
        is farther than ``RECRUIT_DISTANCE_THRESHOLD`` from the restaurant and
        funds allow.

        Args:
            order: The pending :class:`Order`.

        Returns:
            tuple: ``(rider, recruited)`` where ``recruited`` is True when a
            new rider was added for this order.

        Raises:
            NoRiderAvailableError: If no rider can take the order.
        """
        rider = find_best_rider_for_order(order)
        recruited = False
        needs_recruit = (
            rider is None
            or PathPlanner.manhattan(rider.position, order.res_pos)
            > config.RECRUIT_DISTANCE_THRESHOLD
        )
        if needs_recruit:
            new_rider = self._system.recruit_rider()
            if new_rider is not None:
                recruited = True
                rider = find_best_rider_for_order(order)
        if rider is None:
            if order in self.orders:
                self.orders.remove(order)
            raise NoRiderAvailableError(
                "no rider has spare capacity and no new rider could be recruited "
                "(check funds and rider limit)")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d (recruited=%s)",
                    order.id, rider.rider_id, recruited)
        return rider, recruited

    def dispatch(self, coords):
        """Create and assign an order in one step.

        Args:
            coords: Four integer coordinates as accepted by create_order.

        Returns:
            tuple: ``(order, rider, recruited)``.
        """
        order = self.create_order(coords)
        try:
            rider, recruited = self.assign_order(order)
        except NoRiderAvailableError:
            raise
        return order, rider, recruited
