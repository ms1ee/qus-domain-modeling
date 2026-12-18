"""Order data model: validation, grid snapping, assignment and completion."""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

Point = Tuple[int, int]

MAP_MAX = 800
CELL_SIZE = 100


def snap_to_cell(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Abnormal values are clamped to the 0-800 map range first.

    Args:
        value: Raw coordinate.

    Returns:
        Multiple of ``CELL_SIZE`` within ``[0, MAP_MAX]``.
    """
    clamped = max(0, min(MAP_MAX, int(value)))
    return (clamped // CELL_SIZE) * CELL_SIZE


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _validate_point(point: Sequence[Any], label: str) -> Point:
    """Validate a two-element integer coordinate.

    Args:
        point: Candidate ``(x, y)`` sequence.
        label: Human-readable name used in error messages.

    Returns:
        The validated point as a tuple of ints.

    Raises:
        ValueError: If the point is malformed or not integer-valued.
    """
    if len(point) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates.")
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers.")
        result.append(value)
    return (result[0], result[1])


def _current_tick() -> int:
    """Return the simulated clock value."""
    return int(globalvar.get_value("current_tick", 0))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinate as entered by the user.
        raw_customer: Customer coordinate as entered by the user.
        res_pos: Restaurant grid cell corner (snapped).
        cus_pos: Customer grid cell corner (snapped).
        status: One of ``created``, ``assigned``, ``picking_up``,
            ``delivering``, ``completed`` or ``cancelled``.
        rider_id: Identifier of the assigned rider, or None.
        created_tick: Simulated time when the order was created.
        picked_up_tick: Time the rider arrived at the restaurant.
        completed_tick: Time the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance per tick for the completed order.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its coordinates to the grid.

        Args:
            res_pos: Restaurant ``(x, y)`` in 0-800.
            cus_pos: Customer ``(x, y)`` in 0-800.

        Raises:
            ValueError: If either point is malformed.
        """
        res = _validate_point(res_pos, "Restaurant")
        cus = _validate_point(cus_pos, "Customer")
        self.id: int = globalvar.next_counter("order_id_counter")
        self.raw_restaurant: Point = res
        self.raw_customer: Point = cus
        self.res_pos: Point = (snap_to_cell(res[0]), snap_to_cell(res[1]))
        self.cus_pos: Point = (snap_to_cell(cus[0]), snap_to_cell(cus[1]))
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.created_tick: int = _current_tick()
        self.picked_up_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is not pending or the rider is unknown.
        """
        if self.status != "created":
            raise ValueError(f"Order {self.id} is already {self.status}.")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist.")
        self.rider_id = rider_id
        self.status = "assigned"
        rider.orders.append(self)

    def mark_picked_up(self, tick: int) -> None:
        """Record arrival at the restaurant and switch to the delivering stage.

        Args:
            tick: Current simulated time.
        """
        self.picked_up_tick = tick
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order delivered and compute its efficiency data.

        Args:
            tick: Current simulated time.
        """
        self.status = "completed"
        self.completed_tick = tick
        self.time_taken = max(0, tick - self.created_tick)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 3)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order.

        Returns:
            Dictionary with all order fields.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
