"""Order data model and coordinate conversion."""

from __future__ import annotations

import itertools
import logging
import math
from typing import Any, Dict, Optional, Tuple

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8

_id_counter = itertools.count(1)

Point = Tuple[int, int]


def validate_coordinate(value: Any) -> int:
    """Validate that a coordinate is an integer in the range 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Coordinate {value!r} must be an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"Coordinate {value} out of range 0-{MAP_SIZE}")
    return value


def to_cell_center(x: int, y: int) -> Point:
    """Convert a coordinate pair to the center of its grid cell.

    ``center = (coord // 100) * 100 + 50``; coordinates equal to 800 are
    mapped into the last cell.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        The ``(center_x, center_y)`` tuple.
    """
    x = validate_coordinate(x)
    y = validate_coordinate(y)
    cx = min(x // CELL_SIZE, GRID_DIM - 1) * CELL_SIZE + CELL_SIZE // 2
    cy = min(y // CELL_SIZE, GRID_DIM - 1) * CELL_SIZE + CELL_SIZE // 2
    return cx, cy


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid-center location.
        cus_pos: Customer grid-center location.
        status: ``pending``, ``assigned``, ``picking_up``, ``delivering``
            or ``completed``.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was assigned.
        complete_tick: Tick at which delivery finished.
        distance: Euclidean distance between restaurant and customer.
        time_taken: Ticks from assignment to completion.
        efficiency: Distance divided by time taken.
        picked_up: True once the rider reached the restaurant.
        accepted: True once the rider logged the acceptance.
    """

    def __init__(self, res_pos: Point, cus_pos: Point) -> None:
        """Create an order and convert both locations to cell centers.

        Args:
            res_pos: Restaurant ``(x, y)`` coordinates (0-800).
            cus_pos: Customer ``(x, y)`` coordinates (0-800).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        self.id = next(_id_counter)
        self.res_pos = to_cell_center(res_pos[0], res_pos[1])
        self.cus_pos = to_cell_center(cus_pos[0], cus_pos[1])
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        self.distance = round(math.hypot(
            self.cus_pos[0] - self.res_pos[0],
            self.cus_pos[1] - self.res_pos[1]), 2)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.picked_up = False
        self.accepted = False

    def assign_to(self, rider_id: int) -> Any:
        """Assign this order to a rider by appending it to ``rider.orders``.

        If several riders share the same ID, the most recently registered
        one is used.

        Args:
            rider_id: ID of the rider receiving the order.

        Returns:
            The rider that received the order.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        if self.status == "completed":
            raise ValueError(f"Order {self.id} is already completed")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in reversed(riders) if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.status = "assigned"
        if self.start_tick is None:
            self.start_tick = int(globalvar.get_value("tick", 0) or 0)
        rider.orders.append(self)
        logger.debug("Order %s assigned to rider %s", self.id, rider_id)
        return rider

    def mark_completed(self, tick: int) -> None:
        """Record completion time and delivery efficiency.

        Args:
            tick: Simulated time at which delivery finished.
        """
        self.complete_tick = tick
        self.status = "completed"
        start = self.start_tick if self.start_tick is not None else tick
        self.time_taken = max(1, tick - start)
        self.efficiency = round(self.distance / self.time_taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
                f"status={self.status})")
