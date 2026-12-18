"""Order data model: coordinate normalisation, lifecycle and delivery metrics.

Order lifecycle (``status``):
    created -> assigned -> picked_up -> completed
"""

from typing import Any, Dict, Optional, Tuple

try:
    from . import globalvar
    from .path_planner import PathPlanner
except ImportError:  # executed as a top-level module (src/ on sys.path)
    import globalvar
    from path_planner import PathPlanner

Point = Tuple[int, int]

COORD_MIN = 0
COORD_MAX = 1000

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"


def _current_tick() -> int:
    """Return the current simulated tick stored in the global variables."""
    return int(globalvar.get_value("tick", 0))


def validate_coordinate(value: Any) -> int:
    """Validate a user supplied coordinate.

    Args:
        value: Value to validate.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(
            f"coordinate {value} is outside the allowed range {COORD_MIN}-{COORD_MAX}"
        )
    return value


def to_grid_point(x: Any, y: Any) -> Point:
    """Convert raw input coordinates to the top-left corner of their grid cell.

    Args:
        x: Raw x coordinate (0-1000).
        y: Raw y coordinate (0-1000).

    Returns:
        ``(grid_x, grid_y)`` with both values multiples of 100 in 0-800.
    """
    return (
        PathPlanner.snap_to_node(validate_coordinate(x)),
        PathPlanner.snap_to_node(validate_coordinate(y)),
    )


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incrementing order identifier.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of "created", "assigned", "picked_up", "completed".
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned to a rider.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        efficiency: Distance covered per tick once completed.
    """

    _id_counter = 0

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, integers in 0-1000.
            cus_pos: ``(x, y)`` customer location, integers in 0-1000.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        self.res_input = self._raw_pair(res_pos)
        self.cus_input = self._raw_pair(cus_pos)
        self.res_pos: Point = to_grid_point(*self.res_input)
        self.cus_pos: Point = to_grid_point(*self.cus_input)

        Order._id_counter += 1
        self.id = Order._id_counter
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_tick = _current_tick()
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.efficiency: Optional[float] = None

    @staticmethod
    def _raw_pair(pos: Any) -> Tuple[int, int]:
        """Validate that ``pos`` is a pair of integers and return it as a tuple."""
        if not isinstance(pos, (tuple, list)) or len(pos) != 2:
            raise ValueError(f"location must be a pair (x, y), got {pos!r}")
        return (validate_coordinate(pos[0]), validate_coordinate(pos[1]))

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from order creation to delivery, or None while in progress."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order #{self.id} is already completed")
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _current_tick()

    def mark_picked_up(self, tick: Optional[int] = None) -> None:
        """Record that the rider has collected the food at the restaurant.

        Args:
            tick: Simulated time of the pickup; defaults to the current tick.
        """
        self.status = STATUS_PICKED_UP
        self.pickup_tick = _current_tick() if tick is None else tick

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and compute delivery efficiency.

        Args:
            tick: Simulated time of the delivery; defaults to the current tick.
        """
        self.status = STATUS_COMPLETED
        self.complete_tick = _current_tick() if tick is None else tick
        duration = self.time_taken
        if duration:
            self.efficiency = round(self.distance / duration, 2)
        else:
            self.efficiency = float(self.distance)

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
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r}, rider_id={self.rider_id})"
