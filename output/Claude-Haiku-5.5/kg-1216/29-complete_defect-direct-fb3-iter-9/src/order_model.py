"""Order data model and grid coordinate conversion utilities.

User input coordinates (0-800) are converted to the centre of their grid
cell: ``center = (value // 100) * 100 + 50`` (clamped to the last cell).
"""

import globalvar
from config import CELL_SIZE, COORD_MAX, COORD_MIN, GRID_DIM

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Value to check.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If ``value`` is not an integer (bools are rejected).
        ValueError: If ``value`` is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(
            f"{name} {value} is outside the allowed range {COORD_MIN}-{COORD_MAX}"
        )
    return value


def to_grid_cell(x: int, y: int) -> tuple:
    """Return the (column, row) grid cell index containing ``(x, y)``.

    Coordinates equal to 800 fall into the last cell (index 7).

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        Tuple ``(grid_x, grid_y)`` with values in 0..7.
    """
    x = validate_coordinate(x, "x")
    y = validate_coordinate(y, "y")
    return min(x // CELL_SIZE, GRID_DIM - 1), min(y // CELL_SIZE, GRID_DIM - 1)


def to_grid_center(x: int, y: int) -> tuple:
    """Convert a raw coordinate into the centre point of its grid cell.

    Formula: ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    gx, gy = to_grid_cell(x, y)
    half = CELL_SIZE // 2
    return gx * CELL_SIZE + half, gy * CELL_SIZE + half


def manhattan(a: tuple, b: tuple) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _parse_point(point, label: str) -> tuple:
    """Validate an ``(x, y)`` pair supplied by the caller."""
    try:
        px, py = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an (x, y) pair") from exc
    return validate_coordinate(px, f"{label} x"), validate_coordinate(py, f"{label} y")


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incrementing order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell centre point.
        cus_pos: Customer grid-cell centre point.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        created_tick: Simulated time when the order was created.
        picked_up_tick: Simulated time of pickup, or None.
        finish_tick: Simulated time of delivery, or None.
        distance: Manhattan distance between restaurant and customer centres.
    """

    _next_id = 1

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range or malformed.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = Order._next_id
        Order._next_id += 1
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.res_pos = to_grid_center(rx, ry)
        self.cus_pos = to_grid_center(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.created_tick = int(globalvar.get_value("tick", 0))
        self.picked_up_tick = None
        self.finish_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    @classmethod
    def from_list(cls, values) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            values: Sequence of exactly four integers.

        Returns:
            A new Order.

        Raises:
            ValueError: If the sequence does not have four elements.
        """
        if len(values) != 4:
            raise ValueError("order must contain exactly four integers")
        return cls(tuple(values[:2]), tuple(values[2:]))

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_accepted(self) -> None:
        """Mark that the rider has started heading to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick: int) -> None:
        """Mark that the rider has collected the food at the restaurant.

        Args:
            tick: Simulated time of pickup.
        """
        self.status = STATUS_DELIVERING
        self.picked_up_tick = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered to the customer.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = STATUS_COMPLETED
        self.finish_tick = tick

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.finish_tick is None:
            return None
        return self.finish_tick - self.created_tick

    def to_dict(self) -> dict:
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "picked_up_tick": self.picked_up_tick,
            "finish_tick": self.finish_tick,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Order":
        """Rebuild an order from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            The restored Order with its original ID.
        """
        order = cls(tuple(data["raw_restaurant"]), tuple(data["raw_customer"]))
        order.id = int(data["id"])
        Order._next_id = max(Order._next_id, order.id + 1)
        order.status = data.get("status", STATUS_PENDING)
        order.rider_id = data.get("rider_id")
        order.created_tick = int(data.get("created_tick", 0))
        order.picked_up_tick = data.get("picked_up_tick")
        order.finish_tick = data.get("finish_tick")
        return order
