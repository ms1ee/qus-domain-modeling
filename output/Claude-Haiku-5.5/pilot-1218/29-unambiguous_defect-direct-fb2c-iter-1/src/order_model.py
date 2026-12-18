"""Order data model."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value
from path_planner import manhattan

Point = Tuple[int, int]

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant (pickup) position as (x, y).
        cus_pos: Customer (drop-off) position as (x, y).
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a new order.

        Args:
            res_pos: Restaurant position (x, y).
            cus_pos: Customer position (x, y).
        """
        self.id: int = next(_ORDER_IDS)
        self.res_pos: Point = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos: Point = (int(cus_pos[0]), int(cus_pos[1]))
        self.status: str = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_tick: int = get_value("tick", 0)
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = get_value("tick", 0)

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up (rider en route to restaurant)."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self, tick: Optional[int] = None) -> None:
        """Record pickup and mark the order as being delivered.

        Args:
            tick: Tick of pickup; defaults to the current tick.
        """
        self.pickup_tick = tick if tick is not None else get_value("tick", 0)
        self.status = STATUS_DELIVERING

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record the completion time.

        Args:
            tick: Completion tick; defaults to the current tick.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        self.complete_tick = tick if tick is not None else get_value("tick", 0)
        self.status = STATUS_COMPLETED

    @property
    def duration(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance units per tick, or None."""
        duration = self.duration
        if not duration:
            return None
        return round(self.distance / duration, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary with all order fields.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "duration": self.duration,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
