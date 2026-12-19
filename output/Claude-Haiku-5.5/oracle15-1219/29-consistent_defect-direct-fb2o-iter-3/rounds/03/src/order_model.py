"""Order data model for the food delivery dispatch system."""

import itertools
import logging
from typing import Any, Dict

from globalvar import get_value
from path_planner import snap_to_cell

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def manhattan_distance(a, b) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: Point ``(x, y)``.
        b: Point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _normalize_position(pos) -> tuple:
    """Snap an ``(x, y)`` pair to grid cell corners.

    Args:
        pos: Sequence of two integer coordinates.

    Returns:
        Tuple ``(x, y)`` of grid-aligned coordinates.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
        TypeError: If a coordinate is not an integer.
    """
    try:
        x, y = pos
    except (TypeError, ValueError) as exc:
        raise ValueError(f"position must contain exactly two coordinates: {pos!r}") from exc
    return snap_to_cell(x), snap_to_cell(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned, or None.
        pickup_time: Tick at which the rider arrived at the restaurant.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance covered per tick, or None until completion.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create a new pending order.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` (integers).
            cus_pos: Customer coordinates ``[x, y]`` (integers).
        """
        self.id = next(Order._id_sequence)
        self.res_pos = _normalize_position(res_pos)
        self.cus_pos = _normalize_position(cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = get_value("tick", 0)
        self.assigned_time = None
        self.pickup_time = None
        self.completion_time = None
        self.distance = manhattan_distance(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    @classmethod
    def reset_id_sequence(cls, next_id: int) -> None:
        """Restart the identifier sequence at ``next_id``.

        Args:
            next_id: The next identifier to issue.

        Returns:
            None
        """
        cls._id_sequence = itertools.count(next_id)

    @property
    def is_active(self) -> bool:
        """Return True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(f"order {self.id} is already {self.status}")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = get_value("tick", 0)

    def mark_completed(self, tick: int) -> None:
        """Record delivery completion and compute delivery efficiency.

        Args:
            tick: Simulated time of delivery.

        Returns:
            None
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(tick - self.start_time, 0)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)
        logger.info("Order %s completed at tick %s", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary of all order attributes.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary produced by :meth:`to_dict`.

        Args:
            data: Serialised order data.

        Returns:
            The reconstructed Order with its original identifier.
        """
        values = dict(data)
        values["res_pos"] = tuple(values["res_pos"])
        values["cus_pos"] = tuple(values["cus_pos"])
        obj = cls.__new__(cls)
        obj.__dict__.update(values)
        return obj

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r}, rider_id={self.rider_id})"
