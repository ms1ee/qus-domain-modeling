"""Order data model: coordinates, lifecycle status and completion data."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import (
    MAP_SIZE,
    Point,
    grid_cell_center,
    is_valid_coordinate,
    manhattan,
    snap_point,
)

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
COMPLETED = STATUS_COMPLETED

_id_counter = itertools.count(1)


def parse_order_coordinates(values: Sequence[object]) -> Tuple[int, int, int, int]:
    """Validate the four raw order coordinates.

    Args:
        values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        The validated coordinates as a 4-tuple of ints.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value lies outside 0..MAP_SIZE.
    """
    if len(values) != 4:
        raise ValueError(
            "exactly four coordinates are required: restaurant_x restaurant_y "
            "customer_x customer_y"
        )
    checked = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate must be an integer, got {value!r}")
        if not is_valid_coordinate(value):
            raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
        checked.append(value)
    return checked[0], checked[1], checked[2], checked[3]


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant: Pickup intersection the rider drives to (grid-snapped).
        customer: Delivery intersection the rider drives to (grid-snapped).
        restaurant_center: Restaurant location converted to its grid cell
            centre (``(x // 100) * 100 + 50``).
        customer_center: Customer location converted to its grid cell centre.
        start_time: Tick at which the order was created.
        distance: Street distance from the assigned rider via the restaurant
            to the customer (set on assignment).
        time_taken: Ticks from creation to completion.
        completion_time: Tick at which the order was delivered.
        efficiency: Distance covered per tick for the delivery.
        status: Lifecycle status string.
        rider_id: Identifier of the assigned rider.
        assigned_time: Tick at which the order was assigned.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.
        """
        self.id: int = next(_id_counter)
        self.restaurant_center: Point = grid_cell_center(int(res_pos[0]), int(res_pos[1]))
        self.customer_center: Point = grid_cell_center(int(cus_pos[0]), int(cus_pos[1]))
        self.restaurant: Point = snap_point(res_pos)
        self.customer: Point = snap_point(cus_pos)
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.distance: float = 0.0
        self.time_taken: int = 0
        self.completion_time: Optional[int] = None
        self.efficiency: float = 0.0
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.assigned_time: Optional[int] = None

    @property
    def restaurant_x(self) -> int:
        """Restaurant x coordinate (intersection)."""
        return self.restaurant[0]

    @property
    def restaurant_y(self) -> int:
        """Restaurant y coordinate (intersection)."""
        return self.restaurant[1]

    @property
    def customer_x(self) -> int:
        """Customer x coordinate (intersection)."""
        return self.customer[0]

    @property
    def customer_y(self) -> int:
        """Customer y coordinate (intersection)."""
        return self.customer[1]

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to the rider with ``rider_id``.

        The order is appended to ``rider.orders``; the rider then drives the
        pickup -> delivery process on its own ticks.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            LookupError: If no rider with that id is in service.
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise LookupError(f"rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.assigned_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.distance = float(
            manhattan(rider.position(), self.restaurant)
            + manhattan(self.restaurant, self.customer)
        )
        self.status = STATUS_ASSIGNED
        rider.orders.append(self)
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def mark_status(self, status: str) -> None:
        """Update the lifecycle status of the order."""
        self.status = status

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick`` and record efficiency data.

        Args:
            tick: Simulated tick of delivery.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.efficiency = (
            self.distance / self.time_taken if self.time_taken > 0 else 0.0
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "start_time": self.start_time,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "restaurant_center": list(self.restaurant_center),
            "customer_center": list(self.customer_center),
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "efficiency": self.efficiency,
            "status": self.status,
            "rider_id": self.rider_id,
        }
