"""Order data model: input validation, grid coordinate conversion, lifecycle."""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8

Point = Tuple[int, int]


def validate_coordinate(value: Any) -> int:
    """Validate a single coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def grid_index(value: int) -> int:
    """Return the grid cell index (0-7) containing a coordinate.

    Values equal to 800 are placed in the last cell.
    """
    value = validate_coordinate(value)
    return min(value // CELL_SIZE, GRID_DIM - 1)


def to_grid_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Formula: ``center = (value // 100) * 100 + 50`` (with the last cell
    clamped so that 800 maps to 750).

    Args:
        value: Input coordinate (0-800).

    Returns:
        Center coordinate of the containing cell.
    """
    return grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(point: Sequence[int]) -> Point:
    """Convert an (x, y) input point to the center of its grid cell."""
    if len(point) != 2:
        raise ValueError(f"point must have 2 coordinates, got {len(point)}")
    return to_grid_center(point[0]), to_grid_center(point[1])


def grid_cell(point: Point) -> Tuple[int, int]:
    """Return the (column, row) grid cell index of a point, each 0-7."""
    return grid_index(point[0]), grid_index(point[1])


class Order:
    """A food delivery order with pickup (restaurant) and drop-off (customer).

    Attributes:
        id: Unique order number (auto-incremented).
        raw_restaurant / raw_customer: Coordinates as entered by the user.
        restaurant_pos / customer_pos: Grid cell center points.
        status: "pending", "assigned", "queued", "picking_up", "delivering"
            or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time, assigned_time, picked_up_time, complete_time: Tick stamps.
        distance: Manhattan route length between the two grid centers.
        time_taken: Ticks between creation and completion.
        efficiency: Distance per tick for the completed order.
        path: Positions visited by the rider while executing this order.
    """

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (restaurant_x, restaurant_y), each 0-800.
            cus_pos: (customer_x, customer_y), each 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range or the point is malformed.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("restaurant and customer positions need 2 coordinates each")
        rx, ry = validate_coordinate(res_pos[0]), validate_coordinate(res_pos[1])
        cx, cy = validate_coordinate(cus_pos[0]), validate_coordinate(cus_pos[1])

        Order._id_counter += 1
        self.id: int = Order._id_counter
        self.raw_restaurant: Point = (rx, ry)
        self.raw_customer: Point = (cx, cy)
        self.restaurant_pos: Point = to_grid_point((rx, ry))
        self.customer_pos: Point = to_grid_point((cx, cy))
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = globalvar.get_value("time", 0)
        self.assigned_time: Optional[int] = None
        self.picked_up_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.distance: int = (
            abs(self.restaurant_pos[0] - self.customer_pos[0])
            + abs(self.restaurant_pos[1] - self.customer_pos[1])
        )
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.path: List[Point] = []

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider.

        The order is appended to the rider's ``orders`` list and the rider is
        notified so it can transition from idle to picking up.

        Args:
            rider_id: ID of the target rider.

        Raises:
            ValueError: If the rider does not exist, the order is already
                assigned, or the order is completed.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        if self.rider_id is not None:
            raise ValueError(f"order {self.id} is already assigned to rider {self.rider_id}")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")

        rider.orders.append(self)
        self.rider_id = rider_id
        self.assigned_time = globalvar.get_value("time", 0)
        rider.on_order_assigned(self)
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, complete_time: int) -> None:
        """Mark the order as delivered and record completion statistics.

        Args:
            complete_time: Simulated tick at which delivery finished.
        """
        self.complete_time = complete_time
        self.status = "completed"
        self.time_taken = max(0, complete_time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = float(self.distance)
        logger.info(
            "Order %d completed: time=%d distance=%d efficiency=%.2f",
            self.id, self.time_taken, self.distance, self.efficiency,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "restaurant_pos": list(self.restaurant_pos),
            "customer_pos": list(self.customer_pos),
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "picked_up_time": self.picked_up_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
