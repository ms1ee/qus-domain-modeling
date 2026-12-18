"""Order data model and coordinate conversion helpers."""

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar
from config import CONFIG
from path_planner import PathPlanner, Point


def current_tick() -> int:
    """Return the current simulated tick (0 if unset)."""
    return int(globalvar.get_value("tick") or 0)


def validate_coordinate(value: Any, label: str = "coordinate") -> int:
    """Validate an integer coordinate in the map range.

    Args:
        value: Value to validate.
        label: Name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    limit = int(CONFIG["map_size"])
    if not 0 <= value <= limit:
        raise ValueError(f"{label} {value} is out of range 0-{limit}")
    return value


def validate_point(point: Sequence[Any], label: str) -> Point:
    """Validate an ``(x, y)`` pair of map coordinates.

    Args:
        point: Pair of values.
        label: Name used in error messages.

    Returns:
        The validated point as a tuple of ints.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be an (x, y) pair") from None
    return (
        validate_coordinate(x, f"{label} x"),
        validate_coordinate(y, f"{label} y"),
    )


def grid_index(value: int) -> int:
    """Return the grid cell index for a coordinate.

    Values at the far edge (800) are clamped into the last cell.

    Args:
        value: Coordinate in map units.

    Returns:
        Cell index in ``[0, grid_size - 1]``.
    """
    cell = int(CONFIG["cell_size"])
    last = int(CONFIG["grid_size"]) - 1
    return max(0, min(int(value) // cell, last))


def to_cell_center(point: Point) -> Point:
    """Convert a coordinate pair to the centre of its grid cell.

    ``center = (grid // 100) * 100 + 50`` for each axis.

    Args:
        point: Coordinates within the map.

    Returns:
        The cell centre point.
    """
    cell = int(CONFIG["cell_size"])
    x, y = point
    return (
        grid_index(x) * cell + cell // 2,
        grid_index(y) * cell + cell // 2,
    )


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        pickup_tick: Tick at which the rider reached the restaurant.
        completed_tick: Tick at which delivery finished.
        distance: Planned route length from restaurant to customer.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant, range 0-800.
            cus_pos: ``(x, y)`` of the customer, range 0-800.

        Raises:
            ValueError: If coordinates are invalid.
        """
        raw_res = validate_point(res_pos, "restaurant")
        raw_cus = validate_point(cus_pos, "customer")
        self.id: int = next(Order._id_sequence)
        self.raw_res_pos: Point = raw_res
        self.raw_cus_pos: Point = raw_cus
        self.res_pos: Point = to_cell_center(raw_res)
        self.cus_pos: Point = to_cell_center(raw_cus)
        self.status: str = "pending"
        self.rider_id = None
        self.start_tick: int = current_tick()
        self.pickup_tick = None
        self.completed_tick = None
        planner = PathPlanner()
        self.distance: int = planner.path_length(
            self.res_pos, planner.plan(self.res_pos, self.cus_pos)
        )

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def mark_picking_up(self) -> None:
        """Mark the order as being collected from the restaurant."""
        self.status = "picking_up"

    def mark_delivering(self, tick: int) -> None:
        """Mark that the food was picked up and is on the way.

        Args:
            tick: Tick of pickup.
        """
        self.pickup_tick = int(tick)
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Tick at which the customer received the order.
        """
        self.completed_tick = int(tick)
        self.status = "completed"

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    @property
    def efficiency(self):
        """Distance units covered per tick, or None if not measurable."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
