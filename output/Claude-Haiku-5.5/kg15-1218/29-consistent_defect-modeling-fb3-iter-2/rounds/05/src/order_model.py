"""Order data model: coordinate snapping, lifecycle and history fields."""

from typing import Any, Dict, Sequence, Tuple

import globalvar

MAP_LIMIT = 800
CELL_SIZE = 100

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"


def snap_to_grid(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Args:
        value: Raw coordinate in the range 0..800.

    Returns:
        ``(value // 100) * 100`` clamped to the map limits.
    """
    snapped = (int(value) // CELL_SIZE) * CELL_SIZE
    return max(0, min(snapped, MAP_LIMIT))


class Location:
    """A point on the map used for pickup and drop-off locations."""

    def __init__(self, x: int, y: int) -> None:
        """Create a location.

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        self.x = int(x)
        self.y = int(y)

    def as_tuple(self) -> Tuple[int, int]:
        """Return the location as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Location) and self.as_tuple() == other.as_tuple()

    def __hash__(self) -> int:
        return hash(self.as_tuple())

    def __repr__(self) -> str:
        return f"Location({self.x}, {self.y})"


def _unpack_pair(pos: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate and unpack a two-element coordinate sequence."""
    try:
        x, y = pos
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must contain exactly two coordinates") from exc
    x, y = int(x), int(y)
    for value in (x, y):
        if not 0 <= value <= MAP_LIMIT:
            raise ValueError(
                f"{label} coordinate {value} is outside the range 0-{MAP_LIMIT}"
            )
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its coordinates to grid cells.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        res_x, res_y = _unpack_pair(res_pos, "Restaurant")
        cus_x, cus_y = _unpack_pair(cus_pos, "Customer")

        counter = int(globalvar.get_value("order_counter") or 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.restaurant_x = snap_to_grid(res_x)
        self.restaurant_y = snap_to_grid(res_y)
        self.customer_x = snap_to_grid(cus_x)
        self.customer_y = snap_to_grid(cus_y)

        self.status = STATUS_PENDING
        self.rider_id = None
        self.picked_up = False
        self.start_time = int(globalvar.get_value("current_time") or 0)
        self.completion_time = None
        self.distance = (abs(self.restaurant_x - self.customer_x)
                         + abs(self.restaurant_y - self.customer_y))
        self.time_taken = None

    @property
    def pickup_location(self) -> Location:
        """Return the restaurant location."""
        return Location(self.restaurant_x, self.restaurant_y)

    @property
    def dropoff_location(self) -> Location:
        """Return the customer location."""
        return Location(self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider responsible for this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def mark_picked_up(self) -> None:
        """Mark that the rider has collected the order at the restaurant."""
        self.picked_up = True
        self.status = STATUS_PICKED_UP

    def complete(self, completion_time: int) -> None:
        """Mark the order delivered and record delivery efficiency data.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)

    def is_completed(self) -> bool:
        """Return True once the order has been delivered."""
        return self.status == STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order for JSON persistence."""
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
        }
