"""Order data model: coordinate conversion and order lifecycle."""

import itertools
import logging
from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

logger = logging.getLogger(__name__)

PENDING = "pending"
ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"

_order_ids = itertools.count(1)


def to_grid_center(value: int) -> int:
    """Snap a raw map coordinate to the nearest grid location (multiple of 100).

    Locations are the integer-hundred points (100, 200, ...). Values are
    clamped to the 0-800 range and rounded to the nearest hundred, so values
    that are already on a location are kept unchanged.

    Args:
        value: Raw coordinate in units.

    Returns:
        The adjusted coordinate in the range 0-800.

    Raises:
        ValueError: If the value cannot be interpreted as an integer.
    """
    try:
        raw = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"coordinate {value!r} is not an integer") from exc
    clamped = max(0, min(raw, MAP_SIZE))
    snapped = ((clamped + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(0, min(snapped, MAP_SIZE))


def parse_position(position: Sequence[int]) -> Point:
    """Convert an ``[x, y]`` pair to an adjusted grid location.

    Args:
        position: Two raw coordinates.

    Returns:
        The adjusted location ``(x, y)``.
    """
    x, y = position
    return (to_grid_center(x), to_grid_center(y))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        restaurant: Restaurant location point ``(x, y)``.
        customer: Customer location point ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick of delivery, or None.
        distance: Rider travel distance accumulated while serving the order.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in units (0-800).
            cus_pos: ``[customer_x, customer_y]`` in units (0-800).
        """
        self.id = next(_order_ids)
        self.restaurant = parse_position(res_pos)
        self.customer = parse_position(cus_pos)
        self.restaurant_x, self.restaurant_y = self.restaurant
        self.customer_x, self.customer_y = self.customer
        self.status = PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("time", 0)
        self.completion_time = None
        self.distance = 0
        self.time_taken = None

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and credit the order fee.

        Args:
            completion_time: Simulated tick of delivery.
        """
        if self.status == COMPLETED:
            return
        self.status = COMPLETED
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        fee = globalvar.get_value("order_fee", 0)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + fee)
        logger.info("order %d completed in %d ticks", self.id, self.time_taken)

    @property
    def efficiency(self) -> float:
        """Distance covered per tick of elapsed time (0.0 if unfinished)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
