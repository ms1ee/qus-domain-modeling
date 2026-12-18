"""Order data model: coordinate validation, conversion and lifecycle."""

from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, to_cell_point

_next_order_id = 1


def _validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a raw ``(x, y)`` coordinate pair.

    Args:
        point: Two-element sequence of integers.
        label: Name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} must be a pair of coordinates")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is outside the range "
                f"0-{MAP_SIZE}")
    return int(x), int(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order id.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        res_pos, cus_pos: Grid cell-center points used for routing.
        status: "pending", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: Id of the assigned rider, or None.
        start_tick, assigned_tick, completed_tick: Lifecycle timestamps.
        distance: Street (Manhattan) distance restaurant -> customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: distance / time_taken, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: ``(customer_x, customer_y)`` in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        global _next_order_id
        self.raw_res_pos = _validate_point(res_pos, "restaurant")
        self.raw_cus_pos = _validate_point(cus_pos, "customer")
        self.id = _next_order_id
        _next_order_id += 1

        self.res_pos = to_cell_point(*self.raw_res_pos)
        self.cus_pos = to_cell_point(*self.raw_cus_pos)
        self.status = "pending"
        self.rider_id = None
        self.start_tick = globalvar.get_value("time", 0)
        self.assigned_tick = None
        self.completed_tick = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order was assigned to.

        Args:
            rider_id: Id of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = globalvar.get_value("time", 0)

    def mark_completed(self, tick: int) -> None:
        """Mark the order delivered and compute efficiency data.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.completed_tick = tick
        self.time_taken = tick - self.start_tick
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "res_point": list(self.res_pos),
            "cus_point": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r})"
