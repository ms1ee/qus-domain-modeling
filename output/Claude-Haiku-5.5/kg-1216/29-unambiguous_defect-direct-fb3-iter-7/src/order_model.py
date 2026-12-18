"""Order data model: coordinate validation, lifecycle and statistics."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, PathPlanner, manhattan, snap_to_cell_center

logger = logging.getLogger(__name__)

_ORDER_IDS = itertools.count(1)


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("time") or 0)


def validate_coordinate_pair(pair: Sequence[Any]) -> Tuple[int, int]:
    """Validate an ``[x, y]`` pair of integers within the map range.

    Args:
        pair: Sequence of two integers.

    Returns:
        The pair as a tuple of ints.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError("A coordinate must consist of exactly two values.")
    x, y = pair
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Coordinates must be integers.")
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        raise ValueError(f"Coordinates must be within 0-{MAP_SIZE}; got ({x}, {y}).")
    return x, y


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_res_pos / raw_cus_pos: Coordinates exactly as entered.
        res_pos / cus_pos: Grid cell centres used for routing.
        status: ``created``, ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or None.
        start_time, assigned_time, pickup_time, complete_time: Simulated ticks.
        distance: Planned travel distance from restaurant to customer (units).
        efficiency: Distance divided by time taken (units per tick), set on
            completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` of the restaurant (0-800).
            cus_pos: ``[x, y]`` of the customer (0-800).

        Raises:
            ValueError: If either coordinate pair is invalid.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = validate_coordinate_pair(res_pos)
        self.raw_cus_pos = validate_coordinate_pair(cus_pos)
        self.res_pos = snap_to_cell_center(*self.raw_res_pos)
        self.cus_pos = snap_to_cell_center(*self.raw_cus_pos)
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.start_time = _now()
        self.assigned_time: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        planner = PathPlanner()
        distance = planner.path_length(self.res_pos, self.cus_pos)
        self.distance = distance if distance is not None else manhattan(
            self.res_pos, self.cus_pos)
        self.efficiency = 0.0

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to the rider with ``rider_id``.

        Records the assignment and appends the order to the matching rider's
        ``orders`` list (if that rider exists in the global rider list and the
        order is not already present there).
        """
        rider_id = int(rider_id)
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_time = _now()
        for rider in globalvar.get_value("riders") or []:
            if rider.rider_id == rider_id:
                if not any(o is self for o in rider.orders):
                    rider.orders.append(self)
                break

    def mark_picking_up(self) -> None:
        """Mark that the rider has started travelling to the restaurant."""
        self.status = "picking_up"

    def mark_picked_up(self, time: Optional[int] = None) -> None:
        """Mark that the rider has collected the food at the restaurant."""
        self.pickup_time = _now() if time is None else time
        self.status = "delivering"

    def complete(self, time: Optional[int] = None) -> None:
        """Mark the order as delivered and compute efficiency statistics."""
        self.complete_time = _now() if time is None else time
        self.status = "completed"
        duration = self.time_taken or 0
        self.efficiency = round(self.distance / max(1, duration), 2)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
