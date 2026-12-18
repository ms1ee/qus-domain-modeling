"""Order data model and coordinate conversion helpers.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with integer coordinates in the range 0..800. Coordinates are converted to the
centre of their 100x100 grid cell before routing.
"""

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 grid
DEFAULT_DELIVERY_FEE = 100

Point = Tuple[int, int]


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range 0..800.

    Args:
        value: Raw value to validate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} must be within 0..{MAP_SIZE}, got {value}")
    return value


def to_grid_index(value: int) -> int:
    """Convert a map coordinate to its grid index (0..7).

    Values at the far edge (800) are mapped into the last cell.

    Args:
        value: Map coordinate in units.

    Returns:
        Grid index along the axis.
    """
    clamped = min(max(int(value), 0), MAP_SIZE - 1)
    return clamped // CELL_SIZE


def to_cell_center(value: int) -> int:
    """Convert a map coordinate to the centre of its grid cell.

    Implements ``center = (grid_x // 100) * 100 + 50``.

    Args:
        value: Map coordinate in units.

    Returns:
        Centre coordinate of the containing cell.
    """
    return to_grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_input: Raw restaurant coordinates as entered.
        customer_input: Raw customer coordinates as entered.
        restaurant_x, restaurant_y: Restaurant cell-centre coordinates.
        customer_x, customer_y: Customer cell-centre coordinates.
        status: One of "created", "picking_up", "delivering",
            "completed", "rejected".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        time_taken: Ticks between creation and completion.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("an order needs exactly four coordinates")
        rx = validate_coordinate(res_pos[0], "restaurant_x")
        ry = validate_coordinate(res_pos[1], "restaurant_y")
        cx = validate_coordinate(cus_pos[0], "customer_x")
        cy = validate_coordinate(cus_pos[1], "customer_y")

        self.id = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", self.id)

        self.restaurant_input: Point = (rx, ry)
        self.customer_input: Point = (cx, cy)
        self.restaurant_x = to_cell_center(rx)
        self.restaurant_y = to_cell_center(ry)
        self.customer_x = to_cell_center(cx)
        self.customer_y = to_cell_center(cy)

        self.status = "created"
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_time", 0))
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = float(manhattan(self.restaurant_pos, self.customer_pos))

    @property
    def restaurant_pos(self) -> Point:
        """Restaurant cell-centre coordinates as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Point:
        """Customer cell-centre coordinates as a tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> float:
        """Distance covered per tick (0.0 while the order is unfinished)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Bind the order to a rider and start the pickup phase.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = "picking_up"

    def mark_picked_up(self, now: int) -> None:
        """Record arrival at the restaurant and switch to delivery.

        Args:
            now: Current simulated tick.
        """
        self.pickup_time = int(now)
        self.status = "delivering"

    def complete(self, now: int) -> int:
        """Mark the order as delivered and record completion data.

        Args:
            now: Current simulated tick.

        Returns:
            The delivery fee credited to system funds.
        """
        self.completion_time = int(now)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.status = "completed"
        logger.info("Order %d completed in %d tick(s)", self.id, self.time_taken)
        return int(globalvar.get_value("delivery_fee", DEFAULT_DELIVERY_FEE))

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.restaurant_input),
            "customer": list(self.customer_input),
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 3),
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r}, rider={self.rider_id})"
