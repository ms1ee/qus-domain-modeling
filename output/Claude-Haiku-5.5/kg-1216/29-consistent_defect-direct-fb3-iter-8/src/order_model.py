"""Order data model and coordinate conversion helpers."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

from config import CELL_SIZE, INPUT_MAX, INPUT_MIN, MAP_SIZE

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_ACCEPTED = "accepted"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_CREATED, STATUS_ASSIGNED, STATUS_ACCEPTED, STATUS_PICKED_UP)

Point = Tuple[int, int]


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Abnormal values are clamped into the map range ``[0, MAP_SIZE]`` before
    conversion, so ``350 -> 300``, ``800 -> 800`` and ``1000 -> 800``.

    Args:
        value: Raw integer coordinate.

    Returns:
        The snapped coordinate (a multiple of ``CELL_SIZE``).
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return (clamped // CELL_SIZE) * CELL_SIZE


def to_grid_point(x: int, y: int) -> Point:
    """Return the grid point (top-left cell corner) for raw coordinates."""
    return snap_to_grid(x), snap_to_grid(y)


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate four raw coordinates ``[rx, ry, cx, cy]``.

    Args:
        values: Sequence expected to hold exactly four integers.

    Returns:
        A list of the four validated integers.

    Raises:
        ValueError: If the count, type or range of a value is invalid.
    """
    if len(values) != 4:
        raise ValueError("expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y")
    result: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(f"coordinate {value} is out of range {INPUT_MIN}-{INPUT_MAX}")
        result.append(value)
    return result


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of the ``STATUS_*`` constants; ``"completed"`` after delivery.
        rider_id: Identifier of the assigned rider or None.
        start_tick: Tick at which the order was created.
        pickup_tick: Tick at which the rider collected the food.
        completion_tick: Tick at which the order was delivered.
    """

    _id_counter = 0

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_tick: int = 0,
        order_id: Optional[int] = None,
    ) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Raw restaurant coordinates ``(x, y)`` in range 0-1000.
            cus_pos: Raw customer coordinates ``(x, y)`` in range 0-1000.
            start_tick: Simulation tick at creation time.
            order_id: Optional explicit identifier (used when restoring state).

        Raises:
            ValueError: If coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates([*res_pos, *cus_pos])
        self.res_pos: Point = to_grid_point(rx, ry)
        self.cus_pos: Point = to_grid_point(cx, cy)
        if order_id is None:
            Order._id_counter += 1
            order_id = Order._id_counter
        else:
            Order._id_counter = max(Order._id_counter, int(order_id))
        self.id = int(order_id)
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_tick = int(start_tick)
        self.pickup_tick: Optional[int] = None
        self.completion_tick: Optional[int] = None

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer (map units)."""
        return abs(self.res_pos[0] - self.cus_pos[0]) + abs(self.res_pos[1] - self.cus_pos[1])

    def is_active(self) -> bool:
        """Return True while the order has not yet been delivered."""
        return self.status in ACTIVE_STATUSES

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order has already been completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order #{self.id} is already completed")
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def mark_accepted(self) -> None:
        """Mark the order as accepted by its rider."""
        if self.status in (STATUS_CREATED, STATUS_ASSIGNED):
            self.status = STATUS_ACCEPTED

    def mark_picked_up(self, tick: int) -> None:
        """Mark the food as collected at the restaurant."""
        self.status = STATUS_PICKED_UP
        self.pickup_tick = int(tick)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered to the customer."""
        self.status = STATUS_COMPLETED
        self.completion_tick = int(tick)

    def time_taken(self) -> Optional[int]:
        """Return the number of ticks from creation to delivery, if completed."""
        if self.completion_tick is None:
            return None
        return self.completion_tick - self.start_tick

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency as distance units per tick, if completed."""
        taken = self.time_taken()
        if taken is None:
            return None
        if taken <= 0:
            return float(self.distance)
        return self.distance / taken

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "completion_tick": self.completion_tick,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Restore an order from a dictionary produced by :meth:`to_dict`."""
        order = cls(
            tuple(data["res_pos"]),
            tuple(data["cus_pos"]),
            start_tick=data.get("start_tick", 0),
            order_id=data["id"],
        )
        order.status = data.get("status", STATUS_CREATED)
        order.rider_id = data.get("rider_id")
        order.pickup_tick = data.get("pickup_tick")
        order.completion_tick = data.get("completion_tick")
        return order
