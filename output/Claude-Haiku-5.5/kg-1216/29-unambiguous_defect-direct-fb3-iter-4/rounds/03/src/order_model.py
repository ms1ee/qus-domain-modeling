"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with integer coordinates in 0..800. On creation both locations
are snapped to the centers of their grid cells.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import config
import globalvar
from path_planner import PathPlanner

Point = Tuple[int, int]

_ORDER_IDS = itertools.count(1)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _parse_point(value: Sequence[int]) -> Point:
    """Validate an ``(x, y)`` pair of integers within the map bounds.

    Args:
        value: Sequence containing exactly two integers.

    Returns:
        The validated point as a tuple.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    if len(value) != 2:
        raise ValueError("a location must consist of exactly two coordinates")
    x, y = value
    for coordinate in (x, y):
        if isinstance(coordinate, bool) or not isinstance(coordinate, int):
            raise ValueError(f"coordinate {coordinate!r} is not an integer")
        if not 0 <= coordinate <= config.MAP_SIZE:
            raise ValueError(
                f"coordinate {coordinate} is outside the range 0-{config.MAP_SIZE}"
            )
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell center.
        cus_pos: Customer grid cell center.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        recruited: True if a new rider was recruited for this order.
        start_tick: Simulated time when the order was created.
        pickup_tick: Simulated time when the rider reached the restaurant.
        complete_tick: Simulated time when the delivery was completed.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its locations to grid cell centers.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in 0..800.
            cus_pos: ``[customer_x, customer_y]`` in 0..800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = _parse_point(res_pos)
        self.raw_cus_pos = _parse_point(cus_pos)
        self.res_pos = PathPlanner.to_cell_center(*self.raw_res_pos)
        self.cus_pos = PathPlanner.to_cell_center(*self.raw_cus_pos)
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.recruited = False
        self.start_tick = int(globalvar.get_value("tick") or 0)
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None

    @property
    def distance(self) -> int:
        """Manhattan distance in units between restaurant and customer."""
        return PathPlanner.manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from order creation to completion, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency: distance units per tick, or None if unfinished."""
        taken = self.time_taken
        if taken is None:
            return None
        return self.distance / max(taken, 1)

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable summary of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "rider_id": self.rider_id,
            "status": self.status,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, restaurant={self.res_pos}, "
            f"customer={self.cus_pos}, status={self.status!r})"
        )
