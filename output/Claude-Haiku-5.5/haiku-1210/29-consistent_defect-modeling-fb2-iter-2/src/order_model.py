"""Order data model and coordinate conversion helpers."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from constants import (CELL_SIZE, INPUT_MAX, MAP_SIZE, ORDER_ASSIGNED,
                       ORDER_COMPLETED, ORDER_PENDING)

logger = logging.getLogger(__name__)

_order_sequence = itertools.count(1)


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate a user-entered coordinate.

    Args:
        value: Value to check.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= INPUT_MAX:
        raise ValueError(
            f"{name} must be between 0 and {INPUT_MAX}, got {value}")
    return value


def snap_to_cell(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Example: 150 -> 100, 399 -> 300.  Values above the map size are
    clamped to the map boundary (800).

    Args:
        value: Coordinate in map units.

    Returns:
        Snapped coordinate in the range 0..800.
    """
    value = max(0, min(int(value), MAP_SIZE))
    return min((value // CELL_SIZE) * CELL_SIZE, MAP_SIZE)


def _unpack(pos: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate and unpack a 2-element position."""
    if len(pos) != 2:
        raise ValueError(f"{label} position must have two coordinates")
    return (validate_coordinate(pos[0], f"{label} x"),
            validate_coordinate(pos[1], f"{label} y"))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x / restaurant_y: Snapped pickup coordinates.
        customer_x / customer_y: Snapped drop-off coordinates.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider (None until assigned).
        start_time: Simulation tick when the order was created.
        completion_time: Tick when delivery finished (None until then).
        distance: Distance travelled by the rider for this order.
        time_taken: Ticks from creation to completion (None until then).
    """

    def __init__(self, res_pos: Sequence[int],
                 cus_pos: Optional[Sequence[int]] = None) -> None:
        """Create an order from restaurant and customer positions.

        Accepts either ``Order((rx, ry), (cx, cy))`` or the PRD list form
        ``Order([rx, ry, cx, cy])``.

        Args:
            res_pos: (x, y) of the restaurant, 0-1000 (or the 4-element list).
            cus_pos: (x, y) of the customer, 0-1000.

        Raises:
            ValueError: If coordinates are invalid.
        """
        if cus_pos is None:
            if len(res_pos) != 4:
                raise ValueError(
                    "Order needs restaurant and customer positions, or a "
                    "4-element [rx, ry, cx, cy] list")
            res_pos, cus_pos = (res_pos[0], res_pos[1]), (res_pos[2],
                                                          res_pos[3])
        rx, ry = _unpack(res_pos, "restaurant")
        cx, cy = _unpack(cus_pos, "customer")
        self.id = next(_order_sequence)
        self.restaurant_x = snap_to_cell(rx)
        self.restaurant_y = snap_to_cell(ry)
        self.customer_x = snap_to_cell(cx)
        self.customer_y = snap_to_cell(cy)
        self.status = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_time", 0))
        self.completion_time: Optional[int] = None
        self.distance = 0
        self.time_taken: Optional[int] = None
        logger.info("Order %d created: restaurant=(%d,%d) customer=(%d,%d)",
                    self.id, self.restaurant_x, self.restaurant_y,
                    self.customer_x, self.customer_y)

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Snapped restaurant coordinates as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Snapped customer coordinates as a tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> Optional[float]:
        """Distance per tick for completed orders (None otherwise)."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Simulation tick of delivery.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time

    def is_completed(self) -> bool:
        """Return True once the order has been delivered."""
        return self.status == ORDER_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
