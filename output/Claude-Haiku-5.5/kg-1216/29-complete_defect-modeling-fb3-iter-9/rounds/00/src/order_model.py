"""Order data model.

An order is created from the user input
``[restaurant_x, restaurant_y, customer_x, customer_y]`` (each 0-800). The
raw points are stored and also converted to grid cell centers, which are
used for all routing.
"""

from typing import Any, Dict, Sequence, Tuple

from globalvar import get_value, set_value
from grid_map import manhattan, to_cell_center, validate_coordinate

Point = Tuple[int, int]


def _next_order_id() -> int:
    """Issue the next unique order id from the global counter."""
    current = int(get_value("next_order_id", 1) or 1)
    set_value("next_order_id", current + 1)
    return current


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order id.
        status: "created", "assigned", "picking_up", "delivering",
            "completed" or "cancelled".
        res_raw / cus_raw: Validated raw coordinates from the user.
        res_pos / cus_pos: Grid cell center coordinates.
        start_time: Tick when the order was created.
        completion_time: Tick when delivery finished (None until then).
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion (None until then).
        rider_id: Id of the assigned rider (None until assigned).
        trace: Positions visited by the assigned rider, used for display.
        fee_settled: True once the delivery fee has been credited.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer raw coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, each 0-800.
            cus_pos: ``(x, y)`` customer location, each 0-800.

        Raises:
            ValueError: If a point does not have exactly two coordinates or a
                coordinate is out of range.
            TypeError: If a coordinate is not an integer.
        """
        self.res_raw = self._parse_point(res_pos)
        self.cus_raw = self._parse_point(cus_pos)
        self.res_pos = to_cell_center(*self.res_raw)
        self.cus_pos = to_cell_center(*self.cus_raw)
        self.id = _next_order_id()
        self.status = "created"
        self.start_time = int(get_value("current_tick", 0) or 0)
        self.completion_time = None
        self.distance = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken = None
        self.rider_id = None
        self.trace = []
        self.fee_settled = False

    @staticmethod
    def _parse_point(point: Sequence[int]) -> Point:
        """Validate a raw ``(x, y)`` pair."""
        if len(point) != 2:
            raise ValueError("a location needs exactly two coordinates (x y)")
        return (validate_coordinate(point[0]), validate_coordinate(point[1]))

    def assign_to(self, rider_id: int) -> None:
        """Mark this order as assigned to the rider with ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order completed and record completion efficiency data."""
        self.status = "completed"
        self.completion_time = int(tick)
        self.time_taken = int(tick) - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_raw),
            "customer": list(self.cus_raw),
            "restaurant_cell_center": list(self.res_pos),
            "customer_cell_center": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
