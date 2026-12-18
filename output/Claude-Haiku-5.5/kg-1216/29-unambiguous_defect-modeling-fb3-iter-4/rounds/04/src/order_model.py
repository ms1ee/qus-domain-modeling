"""Order data model and coordinate handling.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` input in the range 0-800. Coordinates are snapped to the
nearest street junction (a multiple of 100) so that riders can always
drive to them along the street network.
"""

import itertools
import logging
from typing import Any, Dict, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE
from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

_ORDER_IDS = itertools.count(1)
_planner = PathPlanner()


def validate_coordinate(value: Any) -> int:
    """Validate that ``value`` is an integer within 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an ``int``.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def snap_coordinate(value: int) -> int:
    """Snap a validated coordinate to the nearest multiple of 100.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        The nearest street coordinate, ties rounding upwards.
    """
    value = validate_coordinate(value)
    snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return min(max(snapped, 0), MAP_SIZE)


def _unpack_point(pos: Sequence[Any]) -> Tuple[int, int]:
    """Return validated integer ``(x, y)`` from a two-element sequence."""
    if len(pos) != 2:
        raise ValueError(f"position must have two coordinates, got {pos!r}")
    return validate_coordinate(pos[0]), validate_coordinate(pos[1])


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incremented order identifier.
        restaurant_x, restaurant_y: Snapped pickup coordinates.
        customer_x, customer_y: Snapped drop-off coordinates.
        status: One of ``pending``, ``assigned``, ``completed``, ``rejected``.
        rider_id: ID of the assigned rider, or ``None``.
        start_time: Simulation tick at which the order was created.
        completion_time: Tick of delivery, or ``None``.
        distance: Street distance from restaurant to customer in units.
        time_taken: Ticks between creation and delivery, or ``None``.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer positions.

        Args:
            res_pos: ``(x, y)`` restaurant position, integers in 0-800.
            cus_pos: ``(x, y)`` customer position, integers in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        raw_rx, raw_ry = _unpack_point(res_pos)
        raw_cx, raw_cy = _unpack_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = (raw_rx, raw_ry)
        self.raw_customer = (raw_cx, raw_cy)
        self.restaurant_x = snap_coordinate(raw_rx)
        self.restaurant_y = snap_coordinate(raw_ry)
        self.customer_x = snap_coordinate(raw_cx)
        self.customer_y = snap_coordinate(raw_cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        tick = get_value("current_tick")
        self.start_time = int(tick) if tick is not None else 0
        self.completion_time = None
        self.distance = _planner.distance(self.restaurant_pos, self.customer_pos)
        self.time_taken = None
        logger.info("Order #%d created: restaurant %s customer %s",
                    self.id, self.restaurant_pos, self.customer_pos)

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Snapped restaurant coordinates as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Snapped customer coordinates as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def reject(self) -> None:
        """Mark the order as rejected because no rider could take it."""
        self.status = STATUS_REJECTED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record its efficiency data.

        Args:
            tick: Simulation tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        history = get_value("completed_orders")
        if history is not None:
            history.append(self)
        logger.info("Order #%d completed at tick %d (%d ticks)",
                    self.id, self.completion_time, self.time_taken)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
