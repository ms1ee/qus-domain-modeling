"""Order data model with coordinate normalization and lifecycle tracking."""

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import (
    manhattan,
    snap_to_intersection,
    validate_coordinate,
)

_FIELDS = (
    "id",
    "raw_res_pos",
    "raw_cus_pos",
    "res_pos",
    "cus_pos",
    "status",
    "rider_id",
    "start_time",
    "assigned_time",
    "complete_time",
    "distance",
    "efficiency",
)
_POINT_FIELDS = ("raw_res_pos", "raw_cus_pos", "res_pos", "cus_pos")


def _parse_point(point: Sequence[int], name: str) -> Tuple[int, int]:
    """Validate a two-element coordinate sequence.

    Args:
        point: Sequence [x, y].
        name: Location name used in error messages.

    Returns:
        Validated (x, y) integer tuple.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} location must be [x, y]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} location must have exactly 2 coordinates")
    return (
        validate_coordinate(items[0], f"{name} x"),
        validate_coordinate(items[1], f"{name} y"),
    )


def _now() -> int:
    """Return the current simulation time."""
    return globalvar.get_value("time") or 0


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant position snapped to a street intersection.
        cus_pos: Customer position snapped to a street intersection.
        status: created, unassigned, assigned, picking_up, delivering,
            or completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulation tick when the order was created.
        assigned_time: Tick of assignment, or None.
        complete_time: Tick of completion, or None.
        distance: Manhattan distance from restaurant to customer.
        efficiency: Distance per tick for completed orders.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and normalize its coordinates.

        Args:
            res_pos: Restaurant coordinates [x, y] in the range 0-800.
            cus_pos: Customer coordinates [x, y] in the range 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        raw_res = _parse_point(res_pos, "restaurant")
        raw_cus = _parse_point(cus_pos, "customer")
        self.id = next(Order._id_counter)
        self.raw_res_pos = raw_res
        self.raw_cus_pos = raw_cus
        self.res_pos = (snap_to_intersection(raw_res[0]), snap_to_intersection(raw_res[1]))
        self.cus_pos = (snap_to_intersection(raw_cus[0]), snap_to_intersection(raw_cus[1]))
        self.status = "created"
        self.rider_id = None
        self.start_time = _now()
        self.assigned_time = None
        self.complete_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_time = _now()

    def complete(self, now: int) -> None:
        """Mark the order as completed and compute delivery efficiency.

        Args:
            now: Simulation tick of delivery.
        """
        self.complete_time = now
        self.status = "completed"
        elapsed = self.elapsed_time()
        if elapsed and elapsed > 0:
            self.efficiency = round(self.distance / elapsed, 3)
        else:
            self.efficiency = float(self.distance)

    def elapsed_time(self) -> Any:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.complete_time is None:
            return None
        return max(0, self.complete_time - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order for persistence.

        Returns:
            Dictionary of order fields.
        """
        return {field: getattr(self, field) for field in _FIELDS}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary produced by ``to_dict``.

        Args:
            data: Serialized order fields.

        Returns:
            The reconstructed Order.
        """
        order = cls.__new__(cls)
        for field in _FIELDS:
            value = data.get(field)
            if field in _POINT_FIELDS and value is not None:
                value = tuple(value)
            setattr(order, field, value)
        order.id = int(order.id)
        return order

    @classmethod
    def reset_counter(cls, next_id: int) -> None:
        """Set the next order ID to be issued.

        Args:
            next_id: The first ID to use for new orders.
        """
        cls._id_counter = itertools.count(next_id)
