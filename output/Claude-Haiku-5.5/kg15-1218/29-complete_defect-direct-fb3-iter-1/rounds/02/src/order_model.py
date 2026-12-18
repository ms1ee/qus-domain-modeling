"""Order data model and coordinate conversion.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]`` with values in 0-800. Coordinates are converted to
the centers of their 100x100 grid cells.
"""

from __future__ import annotations

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8


def validate_coordinate(value, label: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within 0-800.

    Args:
        value: Value to validate.
        label: Name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{label} must be within 0-{MAP_SIZE}, got {value}")
    return value


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. The value 800 (the map edge)
    belongs to the last cell.

    Args:
        value: Coordinate in 0-800.

    Returns:
        Center coordinate of the containing cell.
    """
    cell = min(max(value // CELL_SIZE, 0), GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def _validate_point(point, label: str) -> tuple[int, int]:
    """Validate an ``[x, y]`` location.

    Args:
        point: Two-element list or tuple.
        label: Name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must be [x, y]")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        raw_restaurant: Restaurant location as entered by the user.
        raw_customer: Customer location as entered by the user.
        res_pos: Restaurant grid cell center.
        cus_pos: Customer grid cell center.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed" or "cancelled".
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        pickup_tick: Tick at which the rider reached the restaurant.
        completion_tick: Tick at which the order was delivered.
        time_taken: Ticks from creation to completion, or None.
        distance: Manhattan distance between restaurant and customer centers.
        distance_travelled: Units actually travelled by the rider for this order.
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order and assign it a unique ID.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in 0-800.
            cus_pos: ``[customer_x, customer_y]`` in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = _validate_point(res_pos, "Restaurant")
        cx, cy = _validate_point(cus_pos, "Customer")
        counter = globalvar.get_value("order_id_counter", 0) + 1
        globalvar.set_value("order_id_counter", counter)

        self.id = counter
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.res_pos = (to_cell_center(rx), to_cell_center(ry))
        self.cus_pos = (to_cell_center(cx), to_cell_center(cy))
        self.status = "pending"
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.pickup_tick = None
        self.completion_tick = None
        self.time_taken = None
        self.distance = abs(self.res_pos[0] - self.cus_pos[0]) + abs(
            self.res_pos[1] - self.cus_pos[1]
        )
        self.distance_travelled = 0

    def assign_to(self, rider_id: int) -> None:
        """Record that the order is assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_status(self, status: str) -> None:
        """Set the order status.

        Args:
            status: New status string.
        """
        self.status = status

    def mark_picked_up(self, tick: int) -> None:
        """Record the tick at which the rider reached the restaurant.

        Args:
            tick: Current simulation tick.
        """
        self.pickup_tick = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute its time taken.

        Args:
            tick: Current simulation tick.
        """
        self.status = "completed"
        self.completion_tick = tick
        self.time_taken = tick - self.start_tick

    def cancel(self) -> None:
        """Mark the order as cancelled."""
        self.status = "cancelled"

    def to_dict(self) -> dict:
        """Return a JSON-serializable representation of the order.

        Returns:
            Dictionary with the order's fields.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "completion_tick": self.completion_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "distance_travelled": self.distance_travelled,
        }
