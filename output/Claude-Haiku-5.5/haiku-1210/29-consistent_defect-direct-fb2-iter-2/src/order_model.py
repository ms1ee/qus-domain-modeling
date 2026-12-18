"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are snapped to the top-left corner of
their grid cell on creation.
"""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner, snap_to_grid

logger = logging.getLogger("dispatch.order")

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"

_id_counter = itertools.count(1)


def _as_pair(value: Sequence[int], name: str) -> Tuple[int, int]:
    """Convert a 2-element sequence to a pair of ints.

    Raises:
        ValueError: If the value is not a pair of numbers.
    """
    try:
        x, y = value
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a pair of coordinates") from exc
    return int(x), int(y)


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier (auto-incrementing).
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of pending, assigned, picked_up, completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which a rider was assigned.
        picked_up_tick: Tick at which the rider reached the restaurant.
        completed_tick: Tick at which the order was delivered.
        distance: Street distance from restaurant to customer (units).
        efficiency: Distance per tick of delivery time, set on completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Raw restaurant coordinates ``(x, y)``.
            cus_pos: Raw customer coordinates ``(x, y)``.

        Raises:
            ValueError: If either position is not a pair of numbers.
        """
        self.id: int = next(_id_counter)
        self.res_pos: Tuple[int, int] = snap_to_grid(*_as_pair(res_pos, "restaurant"))
        self.cus_pos: Tuple[int, int] = snap_to_grid(*_as_pair(cus_pos, "customer"))
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick: int = _now()
        self.assigned_tick: Optional[int] = None
        self.picked_up_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance: int = PathPlanner.route_length(
            PathPlanner.plan(self.res_pos, self.cus_pos)
        )
        self.efficiency: Optional[float] = None

    # Read-only aliases for timing data, matching common naming.
    @property
    def start_time(self) -> int:
        """Alias of ``start_tick``."""
        return self.start_tick

    @property
    def assigned_time(self) -> Optional[int]:
        """Alias of ``assigned_tick``."""
        return self.assigned_tick

    @property
    def picked_up_time(self) -> Optional[int]:
        """Alias of ``picked_up_tick``."""
        return self.picked_up_tick

    @property
    def completed_time(self) -> Optional[int]:
        """Alias of ``completed_tick``."""
        return self.completed_tick

    @property
    def end_time(self) -> Optional[int]:
        """Alias of ``completed_tick``."""
        return self.completed_tick

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order {self.id} is already completed")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _now()
        logger.debug("Order %d assigned to rider %d", self.id, rider_id)

    def mark_picked_up(self, tick: Optional[int] = None) -> None:
        """Record that the rider has collected the food at the restaurant."""
        self.status = STATUS_PICKED_UP
        self.picked_up_tick = _now() if tick is None else tick

    def mark_completed(self, tick: Optional[int] = None) -> None:
        """Record delivery completion and compute delivery efficiency.

        Efficiency is ``distance / duration`` in units per tick.
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = _now() if tick is None else tick
        duration = self.duration
        if duration is not None and duration > 0:
            self.efficiency = round(self.distance / duration, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info("Order %d completed at tick %d", self.id, self.completed_tick)

    @property
    def duration(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
