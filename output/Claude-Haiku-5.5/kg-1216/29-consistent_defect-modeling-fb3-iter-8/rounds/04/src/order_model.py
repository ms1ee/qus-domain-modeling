"""Order data model: coordinate normalisation, lifecycle and delivery metrics."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_sequence = itertools.count(1)


def snap_coordinate(value: int) -> int:
    """Convert a single coordinate to the top-left corner of its grid cell.

    The result is clamped to the map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate supplied by the user.

    Returns:
        The snapped coordinate, e.g. ``250`` becomes ``200``.
    """
    snapped = (int(value) // CELL_SIZE) * CELL_SIZE
    return max(0, min(snapped, MAP_SIZE))


def snap_point(point: Sequence[int]) -> Tuple[int, int]:
    """Convert an ``(x, y)`` point to its grid cell corner.

    Args:
        point: Sequence of two integers.

    Returns:
        Tuple ``(x, y)`` of snapped coordinates.
    """
    return snap_coordinate(point[0]), snap_coordinate(point[1])


def manhattan_distance(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incremented order identifier.
        status: Lifecycle state (pending, assigned, picking_up, delivering,
            completed).
        restaurant_x, restaurant_y: Snapped restaurant grid corner.
        customer_x, customer_y: Snapped customer grid corner.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick when the order was delivered, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates (0-800 range).
            cus_pos: ``(x, y)`` customer coordinates (0-800 range).
        """
        self.id: int = next(_order_sequence)
        self.restaurant_x, self.restaurant_y = snap_point(res_pos)
        self.customer_x, self.customer_y = snap_point(cus_pos)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("simulated_time", 0))
        self.completion_time: Optional[int] = None
        self.distance: float = float(manhattan_distance(self.restaurant, self.customer))
        self.time_taken: Optional[int] = None

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant grid corner as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer grid corner as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        logger.info("Order #%d assigned to rider #%d", self.id, rider_id)

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record delivery metrics.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.status = STATUS_COMPLETED
        logger.info("Order #%d completed at tick %d", self.id, self.completion_time)

    def is_active(self) -> bool:
        """Return True while the order has not been delivered."""
        return self.status != STATUS_COMPLETED

    def efficiency(self) -> float:
        """Return delivery efficiency as distance units covered per tick.

        Returns 0.0 while the order is not completed or took no time.
        """
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency(),
        }
