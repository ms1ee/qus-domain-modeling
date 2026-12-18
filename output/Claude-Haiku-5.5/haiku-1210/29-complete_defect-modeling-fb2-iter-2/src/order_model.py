"""Order data model: validation, grid conversion and lifecycle updates."""

from __future__ import annotations

import itertools

from config import MAP_SIZE
from globalvar import get_value
from path_planner import access_point, cell_center, manhattan

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_default_ids = itertools.count(1)


def validate_position(pos) -> tuple:
    """Validate an (x, y) pair of integers within the map range.

    Args:
        pos: Two-element sequence of coordinates.

    Returns:
        Tuple (x, y) of validated integers.

    Raises:
        ValueError: If the shape, type or range of the coordinates is invalid.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError("position must be a pair [x, y]") from None
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate must be an integer, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Input format is ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
    Raw coordinates are kept for reference, and the grid cell centres and
    street access points are derived from them.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Raw restaurant coordinates.
        customer_x, customer_y: Raw customer coordinates.
        restaurant_cell, customer_cell: GridCell objects for the locations.
        restaurant_access, customer_access: Street points used for routing.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time, pickup_time, completion_time: Tick stamps.
        distance: Manhattan distance between the access points.
        time_taken: Ticks from creation to completion.
        fee: Funds earned when the order was completed.
    """

    def __init__(self, res_pos, cus_pos, order_id=None) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: [restaurant_x, restaurant_y] integers in 0-800.
            cus_pos: [customer_x, customer_y] integers in 0-800.
            order_id: Optional explicit ID; otherwise a module counter is used.

        Raises:
            ValueError: If either position is invalid.
        """
        rx, ry = validate_position(res_pos)
        cx, cy = validate_position(cus_pos)
        self.id = order_id if order_id is not None else next(_default_ids)
        self.restaurant_x = rx
        self.restaurant_y = ry
        self.customer_x = cx
        self.customer_y = cy
        self.restaurant_cell = cell_center(rx, ry)
        self.customer_cell = cell_center(cx, cy)
        self.restaurant_access = access_point(rx, ry)
        self.customer_access = access_point(cx, cy)
        self.distance = manhattan(self.restaurant_access, self.customer_access)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = int(get_value("current_tick") or 0)
        self.pickup_time = None
        self.completion_time = None
        self.time_taken = None
        self.fee = 0

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Record that the rider has started heading to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self, tick: int) -> None:
        """Record pickup at the restaurant.

        Args:
            tick: Simulated tick of the pickup.
        """
        self.pickup_time = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick: int, fee: int) -> int:
        """Mark the order as delivered and compute its efficiency data.

        Args:
            tick: Simulated tick of the delivery.
            fee: Funds earned for this delivery.

        Returns:
            The fee earned.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.fee = fee
        self.status = STATUS_COMPLETED
        return fee

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "fee": self.fee,
        }
