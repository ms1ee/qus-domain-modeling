"""Order data model, input validation and grid coordinate conversion."""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar

logger = logging.getLogger("dispatch.order")

GRID_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
CELL_CENTER_OFFSET = 50

PENDING = "pending"
ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"
ACTIVE_STATUSES = (ASSIGNED, PICKING_UP, DELIVERING)


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer in the range 0-800.

    Args:
        value: Value to check.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}.")
    if not 0 <= value <= GRID_SIZE:
        raise ValueError(f"{name} must be within 0-{GRID_SIZE}, got {value}.")
    return value


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. The value 800 belongs to the
    last cell so the result stays on the map.

    Args:
        value: Integer coordinate in 0-800.

    Returns:
        The cell-centre coordinate.
    """
    value = validate_coordinate(value)
    cell = min(value // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE + CELL_CENTER_OFFSET


def _parse_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair supplied by the user."""
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must be a pair (x, y).")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


def _next_order_id() -> int:
    """Issue the next unique order identifier."""
    counter = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinate as entered by the user.
        raw_cus_pos: Customer coordinate as entered by the user.
        res_pos: Restaurant grid-cell centre ``(x, y)``.
        cus_pos: Customer grid-cell centre ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Simulation tick when the order was created.
        complete_tick: Tick when the order was delivered, or None.
        distance: Distance travelled by the rider while serving the order.
        time_taken: Ticks between creation and completion, or None.
        efficiency: Distance per tick for the completed order, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: ``(customer_x, customer_y)`` in 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        raw_res = _parse_point(res_pos, "Restaurant")
        raw_cus = _parse_point(cus_pos, "Customer")
        self.id: int = _next_order_id()
        self.raw_res_pos: Tuple[int, int] = raw_res
        self.raw_cus_pos: Tuple[int, int] = raw_cus
        self.res_pos: Tuple[int, int] = (
            to_cell_center(raw_res[0]),
            to_cell_center(raw_res[1]),
        )
        self.cus_pos: Tuple[int, int] = (
            to_cell_center(raw_cus[0]),
            to_cell_center(raw_cus[1]),
        )
        self.status: str = PENDING
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(globalvar.get_value("tick", 0))
        self.complete_tick: Optional[int] = None
        self.distance: int = 0
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        logger.info(
            "Order %d created: restaurant %s, customer %s",
            self.id, self.res_pos, self.cus_pos,
        )

    @classmethod
    def from_list(cls, values: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        if not isinstance(values, (list, tuple)) or len(values) != 4:
            raise ValueError(
                "Order must be [restaurant_x, restaurant_y, customer_x, customer_y]."
            )
        return cls((values[0], values[1]), (values[2], values[3]))

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being collected from the restaurant."""
        self.status = PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the order as picked up and on its way to the customer."""
        self.status = DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute delivery statistics.

        Args:
            tick: Simulation tick at which the delivery finished.
        """
        self.status = COMPLETED
        self.complete_tick = int(tick)
        self.time_taken = max(0, self.complete_tick - self.start_tick)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info(
            "Order %d completed at tick %d (distance %d, time %d)",
            self.id, self.complete_tick, self.distance, self.time_taken,
        )

    @property
    def is_active(self) -> bool:
        """True while the order is assigned but not yet delivered."""
        return self.status in ACTIVE_STATUSES

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
