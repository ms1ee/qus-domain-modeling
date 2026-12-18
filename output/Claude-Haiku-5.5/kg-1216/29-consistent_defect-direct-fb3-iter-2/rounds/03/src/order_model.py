"""Order data model and coordinate utilities."""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
INPUT_MIN = 0
INPUT_MAX = 1000


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate the four order coordinates.

    Args:
        values: Sequence of [restaurant_x, restaurant_y, customer_x,
            customer_y].

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside the accepted input range 0-1000.
    """
    if len(values) != 4:
        raise ValueError("exactly four coordinates are required")
    result: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(
                f"coordinate {value} is out of range "
                f"{INPUT_MIN}-{INPUT_MAX}")
        result.append(value)
    return result


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values are clamped to the map first, so 800 stays on the map edge.

    Args:
        value: Raw coordinate.

    Returns:
        Coordinate that is a multiple of 100 within 0-800.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    return (clamped // CELL_SIZE) * CELL_SIZE


def _as_point(value: Sequence[int]) -> Point:
    """Convert a two-item sequence into an integer point."""
    if len(value) != 2:
        raise ValueError("a point needs exactly two coordinates")
    return int(value[0]), int(value[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incrementing order identifier.
        raw_res_pos / raw_cus_pos: Coordinates as entered by the user.
        res_pos / cus_pos: Grid-snapped restaurant and customer points.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        created_time / assigned_time / pickup_time / completed_time: Ticks.
        distance: Manhattan distance between restaurant and customer.
        travelled: Total units moved by the rider for this order.
        efficiency: Distance per tick (distance / time taken) once completed.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [x, y] of the restaurant.
            cus_pos: [x, y] of the customer.
        """
        res = _as_point(res_pos)
        cus = _as_point(cus_pos)
        Order._id_counter += 1
        self.id = Order._id_counter
        self.raw_res_pos: Point = res
        self.raw_cus_pos: Point = cus
        self.res_pos: Point = (snap_to_grid(res[0]), snap_to_grid(res[1]))
        self.cus_pos: Point = (snap_to_grid(cus[0]), snap_to_grid(cus[1]))
        self.status = self.PENDING
        self.rider_id: Optional[int] = None
        self.created_time = int(globalvar.get_value("tick", 0))
        self.assigned_time: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.travelled = 0
        self.efficiency: Optional[float] = None

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.created_time

    @property
    def completion_time(self) -> Optional[int]:
        """Alias of ``completed_time``."""
        return self.completed_time

    @property
    def end_time(self) -> Optional[int]:
        """Alias of ``completed_time``."""
        return self.completed_time

    @property
    def delivered_time(self) -> Optional[int]:
        """Alias of ``completed_time``."""
        return self.completed_time

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to rider.orders.

        Args:
            rider_id: ID of an existing rider.

        Raises:
            ValueError: If the order is already assigned or the rider does
                not exist.
        """
        if self.rider_id is not None:
            raise ValueError(f"order {self.id} is already assigned")
        for rider in globalvar.get_value("riders", []):
            if rider.rider_id == rider_id:
                break
        else:
            raise ValueError(f"rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = self.ASSIGNED
        self.assigned_time = int(globalvar.get_value("tick", 0))
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, time: Optional[int] = None) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            time: Tick at which the delivery finished. Defaults to the
                current simulation tick.
        """
        if time is None:
            time = int(globalvar.get_value("tick", 0))
        self.status = self.COMPLETED
        self.completed_time = int(time)
        duration = self.time_taken or 0
        self.efficiency = (round(self.distance / duration, 2)
                           if duration > 0 else 0.0)
        logger.info("Order %d completed at tick %d", self.id,
                    self.completed_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_restaurant": list(self.raw_res_pos),
            "raw_customer": list(self.raw_cus_pos),
            "created_time": self.created_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "travelled": self.travelled,
            "efficiency": self.efficiency,
        }
