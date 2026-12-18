"""Order data model: coordinate conversion, assignment and completion."""

import math
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import MAP_SIZE, Point, to_cell_center

PENDING = "pending"
ASSIGNED = "assigned"
COMPLETED = "completed"


def _validate_point(point: Sequence[Any], label: str) -> Point:
    """Validate an input coordinate pair.

    Args:
        point: Sequence ``(x, y)`` of integers.
        label: Name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the format, type or range is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must be a pair (x, y)")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinate {value!r} is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is out of range 0-{MAP_SIZE}"
            )
        coords.append(value)
    return coords[0], coords[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        res_pos, cus_pos: Grid cell center points used for routing.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Euclidean distance between the two cell centers.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance per tick after completion, or None.
        status: ``pending``, ``assigned`` or ``completed``.
        rider_id: Assigned rider identifier or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert its coordinates to cell centers.

        Args:
            res_pos: Restaurant location ``(x, y)`` in range 0-800.
            cus_pos: Customer location ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        raw_res = _validate_point(res_pos, "restaurant")
        raw_cus = _validate_point(cus_pos, "customer")

        self.id = int(globalvar.get_value("order_id_counter", 0)) + 1
        globalvar.set_value("order_id_counter", self.id)

        self.raw_res_pos = raw_res
        self.raw_cus_pos = raw_cus
        self.res_pos = to_cell_center(*raw_res)
        self.cus_pos = to_cell_center(*raw_cus)
        self.start_time = int(globalvar.get_value("simulated_time", 0))
        self.completion_time: Optional[int] = None
        self.distance = float(
            math.hypot(
                self.res_pos[0] - self.cus_pos[0],
                self.res_pos[1] - self.cus_pos[1],
            )
        )
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.status = PENDING
        self.rider_id: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the rider does not exist or the order is not
                pending.
        """
        if self.status != PENDING:
            raise ValueError(f"order {self.id} is already {self.status}")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
        self.efficiency = (
            self.distance / self.time_taken if self.time_taken > 0 else None
        )
        self.status = COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
            "efficiency": (
                round(self.efficiency, 4) if self.efficiency is not None else None
            ),
            "status": self.status,
            "rider_id": self.rider_id,
        }
