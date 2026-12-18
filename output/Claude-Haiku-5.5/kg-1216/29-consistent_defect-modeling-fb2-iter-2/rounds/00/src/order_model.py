"""Order data model for the food delivery dispatch simulator.

An :class:`Order` describes a pickup at a restaurant and a drop-off at a
customer. Raw input coordinates (0-1000) are validated and then snapped to
the top-left corner of their 100x100 grid cell, as required by the PRD.
"""

import itertools
from typing import Any, Dict, Optional, Tuple

import globalvar

CELL_SIZE = 100
MAP_SIZE = 800
INPUT_MAX = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_order_ids = itertools.count(1)


def validate_coordinate(value: Any) -> int:
    """Validate a single coordinate value.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        ValueError: If the value is not an integer or is outside 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= INPUT_MAX:
        raise ValueError(f"coordinate {value} is outside the allowed range 0-{INPUT_MAX}")
    return value


def snap_to_grid(value: int) -> int:
    """Snap a coordinate to the top-left corner of its grid cell.

    Values above the map size are clamped to 800 so they stay on the map.

    Args:
        value: Validated coordinate.

    Returns:
        The snapped coordinate in the range 0-800.
    """
    snapped = (value // CELL_SIZE) * CELL_SIZE
    return max(0, min(snapped, MAP_SIZE))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x: Snapped restaurant x coordinate.
        restaurant_y: Snapped restaurant y coordinate.
        customer_x: Snapped customer x coordinate.
        customer_y: Snapped customer y coordinate.
        start_time: Tick at which the order was placed.
        completion_time: Tick at which the order was delivered, or None.
        distance: Street (Manhattan) distance from restaurant to customer.
        time_taken: Ticks from placement to delivery, or None.
        efficiency: Distance covered per tick, or None until completed.
        status: One of the STATUS_* constants.
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Point, cus_pos: Point) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant position as ``(x, y)`` in the range 0-1000.
            cus_pos: Customer position as ``(x, y)`` in the range 0-1000.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must be (x, y) pairs")
        rx, ry = (validate_coordinate(v) for v in res_pos)
        cx, cy = (validate_coordinate(v) for v in cus_pos)

        self.id: int = next(_order_ids)
        self.restaurant_x: int = snap_to_grid(rx)
        self.restaurant_y: int = snap_to_grid(ry)
        self.customer_x: int = snap_to_grid(cx)
        self.customer_y: int = snap_to_grid(cy)
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance: float = float(
            abs(self.restaurant_x - self.customer_x) + abs(self.restaurant_y - self.customer_y)
        )
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None

    @property
    def restaurant(self) -> Point:
        """Return the snapped restaurant point."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Point:
        """Return the snapped customer point."""
        return self.customer_x, self.customer_y

    def is_active(self) -> bool:
        """Return True while the order has not been delivered."""
        return self.status != STATUS_COMPLETED

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up by its rider."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the order as on its way to the customer."""
        self.status = STATUS_DELIVERING

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and compute delivery metrics.

        Args:
            tick: Simulation tick at which delivery happened.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = self.distance
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "order_id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "status": self.status,
            "rider_id": self.rider_id,
        }
