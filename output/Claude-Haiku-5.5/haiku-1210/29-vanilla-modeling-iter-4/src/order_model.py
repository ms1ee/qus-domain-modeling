"""Order data model: coordinate conversion, lifecycle and serialisation."""

import itertools
import logging
import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import GridMap

logger = logging.getLogger("dispatch.order")

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_GRID = GridMap()
_order_ids = itertools.count(1)


def to_grid_center(value: int) -> int:
    """Convert a raw coordinate (0-800) to the centre of its grid cell.

    Args:
        value: Integer coordinate in ``[0, 800]``.

    Returns:
        ``(value // 100) * 100 + 50`` (upper boundary clamped to last cell).

    Raises:
        TypeError: If ``value`` is not an integer.
        ValueError: If ``value`` is outside ``[0, 800]``.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= _GRID.map_size:
        raise ValueError(f"coordinate {value} is outside the range 0-{_GRID.map_size}")
    return _GRID.cell_center(value)


def _parse_point(point: Sequence[Any]) -> Tuple[int, int]:
    """Validate a ``(x, y)`` pair and return it as integers."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"point must be a pair (x, y), got {point!r}")
    return int(x) if _is_int(x) else _raise_type(x), int(y) if _is_int(y) else _raise_type(y)


def _is_int(value: Any) -> bool:
    """Return True for real integers (bool excluded)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _raise_type(value: Any) -> int:
    """Raise a TypeError describing a non-integer coordinate."""
    raise TypeError(f"coordinate must be an integer, got {value!r}")


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        status: One of created, assigned, picking_up, delivering, completed.
        restaurant_x / restaurant_y: Restaurant grid-cell centre.
        customer_x / customer_y: Customer grid-cell centre.
        rider_id: Identifier of the assigned rider, or None.
        created_tick: Tick when the order was created (also its start time).
        start_time: Start time used for timing statistics.
        completion_time: Tick at which the order was delivered.
        distance: Euclidean distance between restaurant and customer.
        time_taken: Ticks between start and completion.
        efficiency: Distance covered per tick (delivery efficiency).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in range 0-800.
            cus_pos: ``(customer_x, customer_y)`` in range 0-800.
        """
        rx, ry = _parse_point(res_pos)
        cx, cy = _parse_point(cus_pos)
        self.id = next(_order_ids)
        self.restaurant_x = to_grid_center(rx)
        self.restaurant_y = to_grid_center(ry)
        self.customer_x = to_grid_center(cx)
        self.customer_y = to_grid_center(cy)
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.created_tick = int(globalvar.get_value("current_tick", 0))
        self.start_time = self.created_tick
        self.completion_time: Optional[int] = None
        self.distance = math.hypot(
            self.restaurant_x - self.customer_x, self.restaurant_y - self.customer_y
        )
        self.time_taken: Optional[int] = None
        self.efficiency = 0.0
        logger.debug("Created order #%d", self.id)

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant grid-cell centre as an ``(x, y)`` tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer grid-cell centre as an ``(x, y)`` tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == STATUS_CREATED:
            self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Set the status to picking_up (rider heading to the restaurant)."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Set the status to delivering (rider heading to the customer)."""
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute timing/efficiency data.

        Args:
            tick: The simulation tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.efficiency = self.distance / self.time_taken if self.time_taken else 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 4),
        }
