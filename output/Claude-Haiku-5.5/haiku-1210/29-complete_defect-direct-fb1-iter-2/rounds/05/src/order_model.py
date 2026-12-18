"""Order data model.

An order stores the raw restaurant and customer input coordinates
(``[x, y]``, 0-800) and the converted grid cell-center points used for
routing. Completion records the completion tick, duration, distance,
efficiency and fee.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

try:
    from . import globalvar
    from .path_planner import (Point, manhattan, to_cell_point,
                               validate_coordinate)
except ImportError:  # loaded as a top-level module
    import globalvar  # type: ignore
    from path_planner import (Point, manhattan,  # type: ignore
                              to_cell_point, validate_coordinate)

ORDER_FEE = 150

PENDING = "pending"
ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"

_id_sequence = itertools.count(1)


def _parse_position(position: Sequence[int]) -> Point:
    """Validate a ``[x, y]`` input pair.

    Args:
        position: Two-element sequence of integer coordinates.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the length is wrong or a value is out of range.
        TypeError: If a value is not an integer.
    """
    if len(position) != 2:
        raise ValueError("a position must contain exactly 2 coordinates")
    return (validate_coordinate(position[0]), validate_coordinate(position[1]))


def _current_tick() -> int:
    """Return the global simulated time (0 when unset)."""
    return globalvar.get_value("tick") or 0


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_input: Raw restaurant coordinates as entered.
        cus_input: Raw customer coordinates as entered.
        res_pos: Restaurant grid cell-center point.
        cus_pos: Customer grid cell-center point.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        completed_tick: Tick at which delivery finished, or None.
        fee: Fee credited on completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant coordinates (0-800).
            cus_pos: ``[x, y]`` customer coordinates (0-800).
        """
        self.res_input = _parse_position(res_pos)
        self.cus_input = _parse_position(cus_pos)
        self.id = next(_id_sequence)
        self.res_pos: Point = to_cell_point(*self.res_input)
        self.cus_pos: Point = to_cell_point(*self.cus_input)
        self.status = PENDING
        self.rider_id: Optional[int] = None
        self.start_tick = _current_tick()
        self.completed_tick: Optional[int] = None
        self.fee = 0

    @property
    def distance(self) -> int:
        """Return the Manhattan distance from restaurant to customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def duration(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Return distance per tick for completed orders, else None."""
        if self.duration is None:
            return None
        return self.distance / max(self.duration, 1)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ASSIGNED

    def complete(self, tick: int) -> int:
        """Mark the order as delivered and record completion data.

        Args:
            tick: Simulated time at which delivery finished.

        Returns:
            The fee to credit to the system funds.
        """
        self.completed_tick = tick
        self.status = COMPLETED
        self.fee = ORDER_FEE
        return self.fee

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant_input": list(self.res_input),
            "customer_input": list(self.cus_input),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "duration": self.duration,
            "efficiency": self.efficiency,
            "fee": self.fee,
        }
