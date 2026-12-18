"""Order creation, validation, and assignment.

``find_best_rider_for_order`` selects the nearest rider to the restaurant
(distance-first, straight-line distance). Ties are broken by the number of
orders already assigned, which balances load, and then by rider id. When no
existing rider can take the order, a new rider is recruited automatically if
the system allows it. ``OrderManager`` ties creation, recruitment, and
assignment together.
"""

import logging
import math

import config
from globalvar import get_value, set_value
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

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


def _straight_line_distance(a, b):
    """Return the Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _pick_rider(order):
    """Return the best existing rider with spare capacity, or None.

    Args:
        order: The order to be assigned.
    """
    best = None
    best_key = None
    for rider in get_value("riders", []) or []:
        if len(rider.orders) >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = _straight_line_distance(rider.position, order.res_pos)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def _recruit_rider():
    """Create a new rider and register it in the global rider list.

    Uses the system manager when one is registered (which enforces funds and
    the rider limit). Otherwise a rider is created directly.

    Returns:
        Rider | None: The new rider, or None if recruitment is not possible.
    """
    system = get_value("system")
    if system is not None:
        return system.recruit_rider()
    riders = get_value("riders")
    if riders is None:
        riders = []
        set_value("riders", riders)
    if len(riders) >= config.MAX_RIDERS:
        return None
    new_id = int(get_value("riderIdCounter", 0)) + 1
    set_value("riderIdCounter", new_id)
    rider = Rider(new_id)
    riders.append(rider)
    return rider


def find_best_rider_for_order(order):
    """Return the most suitable rider for an order.

    The primary criterion is the Euclidean distance from the rider to the
    restaurant (distance-first). Riders at their order capacity are skipped.
    Ties are broken by the number of queued orders, then by rider id. If no
    existing rider qualifies, a new rider is recruited automatically.

    Args:
        order: The :class:`order_model.Order` to be assigned.

    Returns:
        Rider | None: The chosen rider, or None if none is available and
        recruitment is impossible.
    """
    rider = _pick_rider(order)
    if rider is None:
        rider = _recruit_rider()
    return rider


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
        order = Order((raw[0], raw[1]), (raw[2], raw[3]))
        self.orders.append(order)
        logger.info("Created order #%d restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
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
        rider = _pick_rider(order)
        recruited = False
        needs_recruit = (
            rider is None
            or _straight_line_distance(rider.position, order.res_pos)
            > config.RECRUIT_DISTANCE_THRESHOLD
        )
        if needs_recruit:
            new_rider = self._system.recruit_rider()
            if new_rider is not None:
                recruited = True
                rider = _pick_rider(order)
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
        rider, recruited = self.assign_order(order)
        return order, rider, recruited
