"""Order data model: validation, coordinate conversion and lifecycle.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with each coordinate in the range 0-800. Coordinates are converted to the
center of their 100x100 grid cell using ``center = (v // 100) * 100 + 50``.
"""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, Point

logger = logging.getLogger(__name__)


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"Coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"Coordinate {value} is outside the 0-{MAP_SIZE} range")
    return value


def to_grid_center(x: int, y: int) -> Point:
    """Convert map coordinates to the center of their grid cell.

    Uses ``center_x = (grid_x // 100) * 100 + 50``. The value 800 is clamped
    into the last cell so that the result stays inside the 8x8 grid.

    Args:
        x: Map x coordinate (0-800).
        y: Map y coordinate (0-800).

    Returns:
        (center_x, center_y) tuple.
    """
    x = validate_coordinate(x)
    y = validate_coordinate(y)
    center_x = (min(x, MAP_SIZE - 1) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2
    center_y = (min(y, MAP_SIZE - 1) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2
    return (center_x, center_y)


def _parse_point(point: Any, label: str) -> Point:
    """Validate an (x, y) pair supplied by the user."""
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must be a pair (x, y)")
    return (validate_coordinate(point[0]), validate_coordinate(point[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incremented order identifier.
        res_raw: Raw restaurant coordinate as entered by the user.
        cus_raw: Raw customer coordinate as entered by the user.
        res_pos: Restaurant grid-cell center.
        cus_pos: Customer grid-cell center.
        status: "created", "assigned", "picking_up", "delivering",
            "completed" or "rejected".
        rider_id: ID of the assigned rider, or None.
        created_tick: Tick at which the order was created.
        completed_tick: Tick at which delivery finished, or None.
        distance: Distance (map units) travelled by riders for this order.
        time_taken: Ticks from creation to completion, or None.
        fee: Income credited to the system on completion.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order.

        Args:
            res_pos: (x, y) restaurant location, each 0-800.
            cus_pos: (x, y) customer location, each 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range or the shape is wrong.
        """
        res = _parse_point(res_pos, "restaurant")
        cus = _parse_point(cus_pos, "customer")
        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)

        self.id = counter
        self.res_raw = res
        self.cus_raw = cus
        self.res_pos = to_grid_center(*res)
        self.cus_pos = to_grid_center(*cus)
        self.status = "created"
        self.rider_id: int | None = None
        self.created_tick = int(globalvar.get_value("tick", 0))
        self.assigned_tick: int | None = None
        self.completed_tick: int | None = None
        self.distance = 0
        self.time_taken: int | None = None
        self.fee = 0
        logger.info("Order %d created: restaurant %s, customer %s",
                    self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to the given rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            RuntimeError: If the order is already completed or rejected.
        """
        if self.status in ("completed", "rejected"):
            raise RuntimeError(f"Order {self.id} cannot be assigned: status is {self.status}")
        self.rider_id = rider_id
        self.assigned_tick = int(globalvar.get_value("tick", 0))
        self.status = "assigned"
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, tick: int | None = None) -> None:
        """Mark the order as delivered and credit the delivery fee.

        Args:
            tick: Completion tick; defaults to the current global tick.

        Raises:
            RuntimeError: If the order has already been completed.
        """
        if self.status == "completed":
            raise RuntimeError(f"Order {self.id} is already completed")
        if tick is None:
            tick = int(globalvar.get_value("tick", 0))
        config = globalvar.get_value("config")
        self.status = "completed"
        self.completed_tick = tick
        self.time_taken = tick - self.created_tick
        self.fee = int(config["order_fee"])
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + self.fee)
        logger.info("Order %d completed at tick %d (fee %d)", self.id, tick, self.fee)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: distance travelled per tick taken (0.0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_raw),
            "customer": list(self.cus_raw),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "fee": self.fee,
        }
