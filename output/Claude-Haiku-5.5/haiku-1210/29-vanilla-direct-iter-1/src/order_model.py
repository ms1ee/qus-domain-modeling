"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` input. Coordinates are validated (integers in 0-800) and
converted to the centre point of their grid cell.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import MAP_SIZE, Point, euclidean, to_grid_point

logger = logging.getLogger("dispatch.order_model")

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_COMPLETED = "completed"


def validate_point(point: Sequence[int], label: str) -> Point:
    """Validate an ``(x, y)`` point with integer coordinates in 0-800.

    Args:
        point: Two-element sequence of integers.
        label: Name used in error messages (e.g. "restaurant").

    Returns:
        Validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must contain exactly two values [x, y]")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is out of range 0-{MAP_SIZE}"
            )
        values.append(value)
    return (values[0], values[1])


def _next_order_id() -> int:
    """Issue the next unique order ID from the global counter."""
    counter = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        res_pos, cus_pos: Grid cell centre points used for routing.
        status: "pending", "assigned" or "completed".
        rider_id: ID of the assigned rider, or None.
        created_tick, assigned_tick, completed_tick: Lifecycle timestamps.
        distance: Euclidean distance between restaurant and customer.
    """

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        created_tick: Optional[int] = None,
    ) -> None:
        """Create an order and convert its coordinates to grid centres.

        Args:
            res_pos: Restaurant ``[x, y]`` (0-800).
            cus_pos: Customer ``[x, y]`` (0-800).
            created_tick: Optional creation tick; defaults to current tick.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        self.raw_res_pos: Point = validate_point(res_pos, "restaurant")
        self.raw_cus_pos: Point = validate_point(cus_pos, "customer")
        self.id: int = _next_order_id()
        self.res_pos: Point = to_grid_point(self.raw_res_pos)
        self.cus_pos: Point = to_grid_point(self.raw_cus_pos)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        if created_tick is None:
            created_tick = int(globalvar.get_value("tick", 0) or 0)
        self.created_tick: int = created_tick
        self.assigned_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance: float = euclidean(self.res_pos, self.cus_pos)
        logger.debug("Created order %s: res=%s cus=%s", self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int, tick: Optional[int] = None) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list (or calling ``Rider.accept_order``).

        Args:
            rider_id: ID of the rider receiving the order.
            tick: Assignment tick; defaults to the current tick.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order {self.id} is already completed")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        if self.assigned_tick is None:
            self.assigned_tick = (
                int(globalvar.get_value("tick", 0) or 0) if tick is None else tick
            )

    def complete(self, tick: Optional[int] = None, rider_id: Optional[int] = None) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Completion tick; defaults to the current tick.
            rider_id: Rider that delivered the order (defaults to assigned rider).
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = (
            int(globalvar.get_value("tick", 0) or 0) if tick is None else tick
        )
        if rider_id is not None:
            self.rider_id = rider_id
        history = globalvar.get_value("order_history")
        if history is not None:
            history.append(self.to_dict())
        logger.info("Order %s completed at tick %s", self.id, self.completed_tick)

    def time_taken(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency as distance units per tick, or None."""
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_restaurant": list(self.raw_res_pos),
            "raw_customer": list(self.raw_cus_pos),
            "distance": round(self.distance, 2),
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken(),
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
