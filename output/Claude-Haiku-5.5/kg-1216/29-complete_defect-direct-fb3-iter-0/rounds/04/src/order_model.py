"""Order data model and coordinate conversion helpers.

Input coordinates range from 0 to 800. Each coordinate is converted to the
centre of its 100-unit grid cell with ``center = (value // 100) * 100 + 50``
(values of 800 are clamped into the last cell).
"""

from __future__ import annotations

from typing import Any

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 x 8 grid

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer in the range 0-800.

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
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


def validate_point(point: Any, name: str = "point") -> tuple[int, int]:
    """Validate an ``[x, y]`` coordinate pair.

    Args:
        point: Sequence of two integers.
        name: Label used in error messages.

    Returns:
        The validated (x, y) tuple.

    Raises:
        ValueError: If the structure or values are invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a pair [x, y], got {point!r}")
    return (
        validate_coordinate(point[0], f"{name} x"),
        validate_coordinate(point[1], f"{name} y"),
    )


def to_grid_center(value: int) -> int:
    """Convert one coordinate to the centre of its grid cell.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        ``(value // 100) * 100 + 50``, with the cell index clamped to 0-7.
    """
    cell = min(max(int(value) // CELL_SIZE, 0), GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x: int, y: int) -> tuple[int, int]:
    """Convert an (x, y) input coordinate to its grid cell centre.

    Args:
        x: X coordinate.
        y: Y coordinate.
    """
    return to_grid_center(x), to_grid_center(y)


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


def _next_order_id() -> int:
    """Increment the global order counter and return the new ID."""
    value = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", value)
    return value


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Validated restaurant input coordinate (x, y).
        cus_pos: Validated customer input coordinate (x, y).
        restaurant_pos: Restaurant grid cell centre.
        customer_pos: Customer grid cell centre.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        accept_tick: Tick at which the rider started the pickup.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which the order was delivered.
        distance: Units travelled by the rider for this order.
        paid: True once the delivery fee has been credited.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in the range 0-800.
            cus_pos: ``[customer_x, customer_y]`` in the range 0-800.

        Raises:
            ValueError: If coordinates are not integers in range.
        """
        self.res_pos = validate_point(res_pos, "restaurant")
        self.cus_pos = validate_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.restaurant_pos = to_grid_point(*self.res_pos)
        self.customer_pos = to_grid_point(*self.cus_pos)
        self.status = STATUS_CREATED
        self.rider_id: int | None = None
        self.start_tick = _current_tick()
        self.accept_tick: int | None = None
        self.pickup_tick: int | None = None
        self.complete_tick: int | None = None
        self.distance = 0
        self.paid = False

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider.

        Raises:
            RuntimeError: If the order is already in progress or finished.
        """
        if self.status not in (STATUS_CREATED, STATUS_ASSIGNED):
            raise RuntimeError(f"order {self.id} cannot be assigned in status {self.status}")
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self, tick: int) -> None:
        """Mark the rider as en route to the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.status = STATUS_PICKING_UP
        if self.accept_tick is None:
            self.accept_tick = tick

    def mark_delivering(self, tick: int) -> None:
        """Mark the food as picked up and on the way to the customer.

        Args:
            tick: Current simulated tick.
        """
        self.status = STATUS_DELIVERING
        self.pickup_tick = tick

    def complete(self, tick: int, distance: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Tick of delivery.
            distance: Units travelled by the rider while fulfilling the order.

        Raises:
            RuntimeError: If the order was already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise RuntimeError(f"order {self.id} is already completed")
        self.status = STATUS_COMPLETED
        self.complete_tick = tick
        self.distance = int(distance)

    @property
    def time_taken(self) -> int | None:
        """Ticks between order creation and delivery, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self) -> float | None:
        """Units travelled per tick for a finished order, or None."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "restaurant_pos": list(self.restaurant_pos),
            "customer_pos": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "accept_tick": self.accept_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
            "paid": self.paid,
        }
