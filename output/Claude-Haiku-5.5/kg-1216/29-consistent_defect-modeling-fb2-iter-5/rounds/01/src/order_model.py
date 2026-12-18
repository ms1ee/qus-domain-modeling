"""Order data model.

An order is created from a restaurant position and a customer position given
as ``(x, y)`` tuples in the range 0-800. Coordinates are converted to the
center of their grid cell using ``center = (v // 100) * 100 + 50`` (per the
PRD coordinate conversion rules). A coordinate of 800 falls into the last
cell (index 7).
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

COORD_MIN = 0
COORD_MAX = 800
CELL_SIZE = 100
GRID_DIMENSION = 8


def _cell_center(value: int) -> int:
    """Return the center coordinate of the grid cell containing ``value``.

    Args:
        value: Coordinate in the range 0-800.
    """
    cell = min(value // CELL_SIZE, GRID_DIMENSION - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def to_cell_origin(point: Sequence[int]) -> Tuple[int, int]:
    """Convert an input point to the center of its grid cell.

    Args:
        point: Pair ``(x, y)`` of integers in the range 0-800.

    Returns:
        Tuple ``(x, y)`` of cell center coordinates.

    Raises:
        TypeError: If a coordinate is not an integer.
        ValueError: If the point has the wrong length or is out of range.
    """
    if len(point) != 2:
        raise ValueError("a location must contain exactly two coordinates")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"coordinate {value!r} is not an integer")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}"
            )
    return _cell_center(x), _cell_center(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x: Restaurant cell center x.
        restaurant_y: Restaurant cell center y.
        customer_x: Customer cell center x.
        customer_y: Customer cell center y.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        accepted: True once the assigned rider has accepted the order.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Distance travelled by the rider for this order (units).
        time_taken: Completion time minus start time, or None.
    """

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order.

        Args:
            res_pos: Restaurant position ``(x, y)``, range 0-800.
            cus_pos: Customer position ``(x, y)``, range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        restaurant = to_cell_origin(res_pos)
        customer = to_cell_origin(cus_pos)
        Order._id_counter += 1
        self.id: int = Order._id_counter
        self.restaurant_x, self.restaurant_y = restaurant
        self.customer_x, self.customer_y = customer
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.accepted: bool = False
        self.start_time: int = globalvar.get_value("time", 0)
        self.completion_time: Optional[int] = None
        self.distance: float = 0.0
        self.time_taken: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant cell center as a tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer cell center as a tuple."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != "pending":
            raise ValueError(f"order {self.id} cannot be assigned from status {self.status}")
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record delivery efficiency data.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
