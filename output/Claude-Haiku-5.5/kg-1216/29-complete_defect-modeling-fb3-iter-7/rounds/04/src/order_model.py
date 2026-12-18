"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]`` with raw coordinates in 0-800. The coordinates are
converted to the centres of their grid cells on construction.
"""

import itertools
from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value
from path_planner import MAP_SIZE, Point, to_cell_center

Coordinate = Tuple[int, int]


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that a value is an integer within the map range.

    Args:
        value: Value to validate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is outside the range 0-{MAP_SIZE}")
    return value


def _parse_point(point: Sequence[Any], label: str) -> Coordinate:
    """Validate a raw (x, y) pair."""
    if len(point) != 2:
        raise ValueError(f"{label} location needs exactly 2 coordinates")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


@dataclass
class DeliveryRecord:
    """Completion data for a delivered order.

    Attributes:
        completion_time: Simulated tick at which the order was delivered.
        efficiency: Distance covered per tick of total order time.
    """

    completion_time: int
    efficiency: float


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell centre (x, y).
        cus_pos: Customer grid-cell centre (x, y).
        status: ``"pending"``, ``"assigned"``, ``"picking_up"``,
            ``"delivering"`` or ``"completed"``.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulated tick at which the order was created.
        distance: Planned route length in units.
        time_taken: Ticks between creation and completion.
        completion_time: Tick of delivery, or None while unfinished.
        delivery_record: DeliveryRecord once completed, otherwise None.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates [x, y] in the range 0-800.
            cus_pos: Customer coordinates [x, y] in the range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is outside the map or the length is wrong.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id: int = next(Order._id_sequence)
        self.raw_restaurant: Coordinate = (rx, ry)
        self.raw_customer: Coordinate = (cx, cy)
        self.res_pos: Point = (to_cell_center(rx), to_cell_center(ry))
        self.cus_pos: Point = (to_cell_center(cx), to_cell_center(cy))
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(get_value("simulated_time", 0) or 0)
        self.distance: float = 0.0
        self.time_taken: int = 0
        self.completion_time: Optional[int] = None
        self.delivery_record: Optional[DeliveryRecord] = None

    @classmethod
    def from_list(cls, values: Sequence[int]) -> "Order":
        """Build an order from the list form ``[rx, ry, cx, cy]``."""
        if len(values) != 4:
            raise ValueError("An order needs exactly 4 coordinates")
        return cls(values[:2], values[2:])

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time: int) -> DeliveryRecord:
        """Mark the order as delivered and record timing and efficiency.

        Args:
            completion_time: Simulated tick of delivery.

        Returns:
            The DeliveryRecord stored on the order.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        efficiency = self.distance / self.time_taken if self.time_taken > 0 else self.distance
        self.delivery_record = DeliveryRecord(self.completion_time, float(efficiency))
        self.status = "completed"
        return self.delivery_record

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "restaurant_cell": list(self.res_pos),
            "customer_cell": list(self.cus_pos),
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
        }
