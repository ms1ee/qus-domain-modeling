"""Order data model.

An order is created from a restaurant position and a customer position.
Both positions are converted to grid cell centers.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import Point, snap_to_grid_center, validate_coordinate

_ORDER_IDS = itertools.count(1)


def _parse_point(value: Sequence[int]) -> Point:
    """Validate a two-element coordinate sequence.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    if len(value) != 2:
        raise ValueError(f"point must have 2 coordinates, got {value!r}")
    return validate_coordinate(value[0]), validate_coordinate(value[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant position as entered by the user.
        raw_cus_pos: Customer position as entered by the user.
        res_pos: Restaurant grid cell center.
        cus_pos: Customer grid cell center.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Assigned rider id or None.
        start_time: Simulated tick when the order was created.
        distance: Distance travelled by the rider while serving the order.
        time_taken: Ticks from creation to completion.
        completion_time: Tick of completion or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order.

        Args:
            res_pos: [restaurant_x, restaurant_y] in 0-800.
            cus_pos: [customer_x, customer_y] in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        raw_res = _parse_point(res_pos)
        raw_cus = _parse_point(cus_pos)
        self.id: int = next(_ORDER_IDS)
        self.raw_res_pos: Point = raw_res
        self.raw_cus_pos: Point = raw_cus
        self.res_pos: Point = snap_to_grid_center(*raw_res)
        self.cus_pos: Point = snap_to_grid_center(*raw_cus)
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        start = globalvar.get_value("simulated_time")
        self.start_time: int = int(start) if start is not None else 0
        self.distance: int = 0
        self.time_taken: int = 0
        self.completion_time: Optional[int] = None

    @property
    def is_completed(self) -> bool:
        """True once the order has been delivered."""
        return self.status == "completed"

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
        }
