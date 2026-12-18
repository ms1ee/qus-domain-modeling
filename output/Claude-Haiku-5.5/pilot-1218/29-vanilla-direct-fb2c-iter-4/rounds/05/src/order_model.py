"""Order data model: coordinate conversion and lifecycle bookkeeping.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with values in 0-800. Each coordinate is converted to the
centre of its 100-unit grid cell, e.g. ``center_x = (x // 100) * 100 + 50``.
"""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value

logger = logging.getLogger(__name__)

GRID_CELL = 100
GRID_COUNT = 8
MAP_SIZE = 800

PENDING = "pending"
ASSIGNED = "assigned"
COMPLETED = "completed"

Point = Tuple[int, int]


def to_grid_center(value: int) -> int:
    """Convert a raw coordinate to the centre of its grid cell.

    Values equal to 800 belong to the last cell (index 7).

    Args:
        value: Integer coordinate in the range 0-800.

    Returns:
        The cell-centre coordinate, e.g. 150 for values 100-199.

    Raises:
        TypeError: If ``value`` is not an integer.
        ValueError: If ``value`` is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    cell = min(value // GRID_CELL, GRID_COUNT - 1)
    return cell * GRID_CELL + GRID_CELL // 2


def to_grid_point(pos: Sequence[int]) -> Point:
    """Convert an ``(x, y)`` pair to grid cell-centre coordinates.

    Args:
        pos: Sequence of exactly two integers.

    Returns:
        The converted ``(x, y)`` tuple.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
    """
    if len(pos) != 2:
        raise ValueError("a position must contain exactly two coordinates")
    return to_grid_center(pos[0]), to_grid_center(pos[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant cell-centre ``(x, y)``.
        cus_pos: Customer cell-centre ``(x, y)``.
        status: ``"pending"``, ``"assigned"`` or ``"completed"``.
        rider_id: Identifier of the assigned rider, if any.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        completed_tick: Tick at which the order was delivered.
        distance: Street (Manhattan) distance between restaurant and customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick of time taken.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order from raw input coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.
        """
        self.id = next(Order._id_counter)
        self.res_pos = to_grid_point(res_pos)
        self.cus_pos = to_grid_point(cus_pos)
        self.status = PENDING
        self.rider_id: Optional[int] = None
        self.start_tick = get_value("tick", 0)
        self.assigned_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider by appending it to ``rider.orders``.

        If the rider is registered in the global rider list the order is
        appended to its ``orders``. If it is not registered, the assignment
        fields are still recorded and a warning is logged, so that callers
        working with standalone rider objects are not interrupted.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        riders = get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        self.rider_id = rider_id
        self.status = ASSIGNED
        self.assigned_tick = get_value("tick", 0)
        if rider is None:
            logger.warning("rider %s is not registered; order %s not queued",
                           rider_id, self.id)
            return
        if self not in rider.orders:
            rider.orders.append(self)

    def mark_completed(self, tick: int) -> None:
        """Record completion time and delivery efficiency.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = COMPLETED
        self.completed_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
