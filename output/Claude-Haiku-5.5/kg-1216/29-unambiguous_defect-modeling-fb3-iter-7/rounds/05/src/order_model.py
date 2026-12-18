"""Order and delivery record data models."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from grid import Grid, MAP_SIZE

_default_ids = itertools.count(1)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def _validate_point(point: Sequence[int]) -> Tuple[int, int]:
    """Validate a (x, y) point, snap it to a street intersection and return it.

    Restaurant and customer locations must be intersections (multiples of
    100), so arbitrary input coordinates are converted to the nearest one.

    Raises:
        ValueError: If the point is malformed or outside the map.
    """
    if len(point) != 2:
        raise ValueError("A point must contain exactly two coordinates")
    x, y = int(point[0]), int(point[1])
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        raise ValueError(f"Coordinate ({x}, {y}) is outside 0-{MAP_SIZE}")
    return (Grid.snap_to_intersection(x), Grid.snap_to_intersection(y))


class DeliveryRecord:
    """Completion data for a delivered order.

    Attributes:
        completion_time: Tick at which the order was delivered.
        efficiency: Ratio of planned to actual distance, between 0 and 1.
    """

    def __init__(self, completion_time: int, efficiency: float) -> None:
        """Create a delivery record."""
        self.completion_time = int(completion_time)
        self.efficiency = float(efficiency)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant: (x, y) pickup location (a street intersection).
        customer: (x, y) delivery location (a street intersection).
        start_time: Tick at which the order was created.
        distance: Distance actually travelled by the rider for this order.
        planned_distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed" or "rejected".
        rider_id: Identifier of the assigned rider, or None.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was completed.
        delivery_record: DeliveryRecord set on completion, or None.
    """

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_time: int = 0,
        order_id: Optional[int] = None,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.
            start_time: Tick at which the order is created.
            order_id: Explicit identifier. A global counter is used if None.

        Raises:
            ValueError: If either point is invalid.
        """
        self.id = int(order_id) if order_id is not None else next(_default_ids)
        self.restaurant = _validate_point(res_pos)
        self.customer = _validate_point(cus_pos)
        self.start_time = int(start_time)
        self.distance = 0.0
        self.planned_distance = float(
            abs(self.restaurant[0] - self.customer[0])
            + abs(self.restaurant[1] - self.customer[1])
        )
        self.time_taken = 0
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.delivery_record: Optional[DeliveryRecord] = None

    @property
    def order_id(self) -> int:
        """Alias of ``id`` matching the domain model."""
        return self.id

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that was assigned to this order.

        Args:
            rider_id: Identifier of the assigned rider.

        Raises:
            ValueError: If the order is already completed or rejected.
        """
        if self.status in (STATUS_COMPLETED, STATUS_REJECTED):
            raise ValueError(f"Order {self.id} cannot be assigned ({self.status})")
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute delivery metrics.

        Efficiency is the planned distance divided by the actual distance,
        capped at 1.0. An order with zero distance counts as fully efficient.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        if self.distance > 0:
            efficiency = min(1.0, self.planned_distance / self.distance)
        else:
            efficiency = 1.0
        self.delivery_record = DeliveryRecord(self.completion_time, efficiency)
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "order_id": self.id,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "start_time": self.start_time,
            "distance": self.distance,
            "planned_distance": self.planned_distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
            "completion_time": self.completion_time,
        }

    def __repr__(self) -> str:
        """Return a debugging representation."""
        return f"Order(id={self.id}, status={self.status!r}, rider={self.rider_id})"
