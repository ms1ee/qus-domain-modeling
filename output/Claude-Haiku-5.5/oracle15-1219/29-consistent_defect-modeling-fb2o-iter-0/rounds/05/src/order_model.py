"""Order data model for the food delivery dispatch simulator."""

from __future__ import annotations

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import CELL_SIZE, GRID_DIMENSIONS

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_ID_SEQUENCE = itertools.count(1)


def to_cell_origin(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values outside the map are clamped to the nearest valid cell, so that
    abnormal coordinates (e.g. 800 or 1000) map onto the last cell.

    Args:
        value: Raw coordinate value.

    Returns:
        The cell origin coordinate, a multiple of CELL_SIZE.
    """
    index = int(value) // CELL_SIZE
    index = max(0, min(index, GRID_DIMENSIONS - 1))
    return index * CELL_SIZE


def _unpack_point(point: Sequence[int]) -> Tuple[int, int]:
    """Return an (x, y) integer tuple from a two element sequence."""
    x, y = point
    return int(x), int(y)


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Pickup cell origin.
        customer_x, customer_y: Delivery cell origin.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was completed, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion, or None.
        efficiency: Distance per tick of delivery time, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert coordinates to grid cell origins.

        Args:
            res_pos: Restaurant (x, y) location in map units (0-800).
            cus_pos: Customer (x, y) location in map units (0-800).
        """
        rx, ry = _unpack_point(res_pos)
        cx, cy = _unpack_point(cus_pos)
        self.id: int = next(_ORDER_ID_SEQUENCE)
        self.restaurant_x: int = to_cell_origin(rx)
        self.restaurant_y: int = to_cell_origin(ry)
        self.customer_x: int = to_cell_origin(cx)
        self.customer_y: int = to_cell_origin(cy)
        self.status: str = STATUS_PENDING
        self.rider_id = None
        self.start_time: int = int(globalvar.get_value("tick", 0))
        self.completion_time = None
        self.distance: float = float(
            abs(self.customer_x - self.restaurant_x)
            + abs(self.customer_y - self.restaurant_y)
        )
        self.time_taken = None
        self.efficiency = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Return the restaurant cell origin as an (x, y) tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Return the customer cell origin as an (x, y) tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that accepted this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and compute delivery statistics.

        Args:
            tick: Simulated time at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = round(self.distance, 2)

    def is_active(self) -> bool:
        """Return True if the order has not been completed yet."""
        return self.status != STATUS_COMPLETED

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
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
