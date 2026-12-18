"""Order data model: coordinates, status, and lifecycle timestamps."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple, Union

from path_planner import is_valid_coordinate, to_grid_point
from rider import find_rider

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _parse_point(point: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate a raw ``(x, y)`` point in the 0-800 range.

    Args:
        point: Two-element sequence of integers.
        label: Human-readable name used in error messages.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location must have exactly 2 values")
    for value in point:
        if not is_valid_coordinate(value):
            raise ValueError(
                f"{label} coordinate {value} is out of range 0-800"
            )
    return int(point[0]), int(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Raw coordinates are snapped to grid cell centres on creation.

    Attributes:
        id: Unique order identifier.
        restaurant_x / restaurant_y: Pickup cell centre.
        customer_x / customer_y: Delivery cell centre.
        status: One of pending, assigned, picking_up, delivering,
            completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, or None.
        distance: Distance travelled by the rider for this order.
        time_taken: Ticks from start to completion, or None.
    """

    _id_counter = itertools.count(1)

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_time: int = 0,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: ``(customer_x, customer_y)`` in 0-800.
            start_time: Creation tick.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        rx, ry = _parse_point(res_pos, "Restaurant")
        cx, cy = _parse_point(cus_pos, "Customer")
        self.id = next(Order._id_counter)
        self.restaurant_x, self.restaurant_y = to_grid_point(rx, ry)
        self.customer_x, self.customer_y = to_grid_point(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(start_time)
        self.completion_time: Optional[int] = None
        self.distance = 0.0
        self.time_taken: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Pickup cell centre as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Delivery cell centre as ``(x, y)``."""
        return self.customer_x, self.customer_y

    @classmethod
    def from_list(
        cls, coords: Sequence[int], start_time: int = 0
    ) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y,
        customer_x, customer_y]``.

        Raises:
            ValueError: If the list does not contain exactly 4 values or
                a coordinate is invalid.
        """
        if len(coords) != 4:
            raise ValueError("Order requires exactly 4 coordinates")
        return cls(
            (coords[0], coords[1]), (coords[2], coords[3]), start_time
        )

    def assign_to(self, rider: Union[int, Any]) -> None:
        """Assign the order to a rider.

        Accepts either a rider ID (the documented form) or a ``Rider``
        object. Records the rider ID, marks the order as assigned, and
        appends the order to the rider's ``orders`` list (once).

        Args:
            rider: Rider ID, or a ``Rider`` instance.
        """
        if hasattr(rider, "rider_id") and hasattr(rider, "orders"):
            target = rider
        else:
            target = find_rider(int(rider))
        rider_id = target.rider_id if target is not None else int(rider)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        if target is not None and self not in target.orders:
            target.orders.append(self)
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and compute its efficiency data.

        Args:
            tick: Tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        logger.info(
            "Order %d completed at tick %d (%d ticks)",
            self.id,
            self.completion_time,
            self.time_taken,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
