"""Order data model.

An order is described by a restaurant location and a customer location,
both given as integer coordinates in the range 0-800. Coordinates are
converted to the centre of their grid cells on creation.
"""

import itertools
from typing import Optional, Sequence, Tuple

import globalvar
from grid_map import GridMap

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_ID_SEQUENCE = itertools.count(1)
_GRID = GridMap()


def to_grid_center(x: int, y: int) -> Tuple[int, int]:
    """Convert a point to the centre of its grid cell.

    Args:
        x: X coordinate in range 0-800.
        y: Y coordinate in range 0-800.

    Returns:
        Tuple ``(center_x, center_y)``.

    Raises:
        ValueError: If the coordinates are invalid.
    """
    return _GRID.to_cell_center(x, y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant: Restaurant grid-centre location ``(x, y)``.
        customer: Customer grid-centre location ``(x, y)``.
        start_time: Simulated tick at which the order was created.
        completion_time: Tick of delivery, or None while unfinished.
        distance: Distance travelled by the rider for this order.
        time_taken: Ticks between creation and completion.
        efficiency: Distance per tick for completed orders.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant position ``(x, y)`` with values 0-800.
            cus_pos: Customer position ``(x, y)`` with values 0-800.

        Raises:
            ValueError: If a position is malformed or out of range.
        """
        self.restaurant = self._normalize_point(res_pos)
        self.customer = self._normalize_point(cus_pos)
        self.id = next(_ORDER_ID_SEQUENCE)
        self.start_time = int(globalvar.get_value("simulated_time", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance = 0.0
        self.time_taken = 0
        self.efficiency = 0.0
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None

    @staticmethod
    def _normalize_point(pos: Sequence[int]) -> Tuple[int, int]:
        """Validate an input point and return its grid-centre location.

        Args:
            pos: Sequence of two integers.

        Returns:
            Grid-centre tuple ``(x, y)``.

        Raises:
            ValueError: If the sequence is malformed or values are invalid.
        """
        try:
            x, y = pos
        except (TypeError, ValueError):
            raise ValueError("Position must be a pair of integers (x, y)")
        for value in (x, y):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"Coordinate must be an integer, got {value!r}")
        return to_grid_center(x, y)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The rider picks the order up by appending it to its ``orders`` list;
        state transitions happen during the rider's ``move()`` calls.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Record delivery completion and efficiency data.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = max(0, completion_time - self.start_time)
        self.efficiency = (
            self.distance / self.time_taken if self.time_taken > 0 else 0.0
        )
        self.status = STATUS_COMPLETED

    def __repr__(self) -> str:
        """Return a concise representation for debugging."""
        return (
            f"Order(id={self.id}, status={self.status}, "
            f"restaurant={self.restaurant}, customer={self.customer})"
        )
