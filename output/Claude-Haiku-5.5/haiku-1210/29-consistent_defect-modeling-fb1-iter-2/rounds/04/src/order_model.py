"""Order data model for the food delivery dispatch simulator.

An order is described by a restaurant location and a customer location, both
given as ``[x, y]`` integer coordinates in the range 0-1000 (the map itself is
800x800 units). Coordinates are converted to the top-left corner of their
100x100 grid cell, which is always a street intersection.
"""

from __future__ import annotations

from typing import Any, Sequence

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
MAX_INPUT_COORDINATE = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)


def validate_coordinate(value: Any) -> int:
    """Validate a single input coordinate.

    Args:
        value: Raw coordinate value.

    Returns:
        The coordinate as an ``int``.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Coordinate {value!r} is not an integer.")
    if not 0 <= value <= MAX_INPUT_COORDINATE:
        raise ValueError(
            f"Coordinate {value} is out of range "
            f"(0-{MAX_INPUT_COORDINATE})."
        )
    return value


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values at or beyond the map edge are clamped to the last cell so that
    the result always lies on the 8x8 map.

    Args:
        value: Validated coordinate in the range 0-1000.

    Returns:
        A multiple of 100 in the range 0-700.
    """
    cell = min(value // CELL_SIZE, GRID_DIMENSION - 1)
    return cell * CELL_SIZE


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incrementing order identifier.
        start_time: Simulation tick at which the order was created.
        res_pos: Snapped restaurant position ``[x, y]``.
        cus_pos: Snapped customer position ``[x, y]``.
        restaurant_x / restaurant_y: Snapped restaurant grid corner.
        customer_x / customer_y: Snapped customer grid corner.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or ``None``.
        completion_time: Tick at which delivery finished, or ``None``.
        time_taken: Ticks between creation and completion.
        distance: Total distance travelled by the rider for this order.
        delivery_efficiency: Distance covered per tick (0.0 if unknown).
    """

    def __init__(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` integers in 0-1000.
            cus_pos: ``[customer_x, customer_y]`` integers in 0-1000.

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Each location must contain exactly two values.")
        rx = validate_coordinate(res_pos[0])
        ry = validate_coordinate(res_pos[1])
        cx = validate_coordinate(cus_pos[0])
        cy = validate_coordinate(cus_pos[1])

        self.id: int = int(globalvar.get_value("order_id_counter") or 0) + 1
        globalvar.set_value("order_id_counter", self.id)
        self.start_time: int = int(globalvar.get_value("current_tick") or 0)

        self.restaurant_x: int = snap_to_grid(rx)
        self.restaurant_y: int = snap_to_grid(ry)
        self.customer_x: int = snap_to_grid(cx)
        self.customer_y: int = snap_to_grid(cy)

        self.res_pos: list[int] = [self.restaurant_x, self.restaurant_y]
        self.cus_pos: list[int] = [self.customer_x, self.customer_y]

        self.status: str = STATUS_PENDING
        self.rider_id: int | None = None
        self.completion_time: int | None = None
        self.time_taken: int = 0
        self.distance: float = 0.0
        self.delivery_efficiency: float = 0.0

    @property
    def restaurant_pos(self) -> tuple[int, int]:
        """Return the restaurant grid corner as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> tuple[int, int]:
        """Return the customer grid corner as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    @property
    def is_active(self) -> bool:
        """Return True while the order is assigned but not yet completed."""
        return self.status in ACTIVE_STATUSES

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time: int, distance: float) -> None:
        """Record delivery completion and derived efficiency metrics.

        Args:
            completion_time: Tick at which the customer was served.
            distance: Total distance the rider travelled for this order.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = completion_time
        self.time_taken = max(completion_time - self.start_time, 0)
        self.distance = round(float(distance), 2)
        if self.time_taken > 0:
            self.delivery_efficiency = round(self.distance / self.time_taken, 4)
        else:
            self.delivery_efficiency = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "start_time": self.start_time,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "rider_id": self.rider_id,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "delivery_efficiency": self.delivery_efficiency,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, status={self.status!r}, "
            f"rider_id={self.rider_id})"
        )
