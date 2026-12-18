"""Order data model and coordinate conversion.

An order holds the restaurant and customer positions as grid cell centres,
the street access intersections used for routing, its lifecycle status and
delivery statistics.

Coordinates given to ``Order`` are adjusted to the map instead of rejected:
non-integer numbers are truncated and values outside 0-800 are clamped to
the map boundary before being snapped to a grid cell centre.
"""

from typing import Any, Dict, Sequence, Tuple

import globalvar
from globalvar import CELL_SIZE, GRID_DIM, MAP_SIZE

Point = Tuple[int, int]

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_point(point: Sequence[Any]) -> Point:
    """Adjust a raw point so that both coordinates lie within the map.

    Each coordinate is converted to an integer (truncating fractions) and
    clamped to the range 0-800.

    Args:
        point: Sequence ``[x, y]``.

    Returns:
        The adjusted point as a tuple of ints.

    Raises:
        ValueError: If the sequence does not contain exactly two numbers.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("A point must contain exactly two coordinates")
    adjusted = []
    for value in point:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Coordinate {value!r} is not a number") from exc
        adjusted.append(min(max(number, 0), MAP_SIZE))
    return (adjusted[0], adjusted[1])


def to_grid_center(x: int, y: int) -> Point:
    """Snap a raw coordinate to the centre of its 100x100 grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` per axis, clamping the cell
    index to the 8x8 grid so that 800 maps to the last cell.

    Args:
        x: Raw X coordinate (0-800).
        y: Raw Y coordinate (0-800).

    Returns:
        The grid cell centre (x, y).
    """
    half = CELL_SIZE // 2
    gx = min(max(int(x) // CELL_SIZE, 0), GRID_DIM - 1)
    gy = min(max(int(y) // CELL_SIZE, 0), GRID_DIM - 1)
    return (gx * CELL_SIZE + half, gy * CELL_SIZE + half)


def access_point(center: Point) -> Point:
    """Return the street intersection used to reach a cell centre.

    Args:
        center: Grid cell centre.

    Returns:
        The top-left street intersection of the cell.
    """
    half = CELL_SIZE // 2
    return (center[0] - half, center[1] - half)


def _next_order_id() -> int:
    """Increment and return the global order counter.

    Returns:
        The new unique order ID.
    """
    counter = int(globalvar.get_value("order_counter", 0) or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        res_access: Street intersection used to reach the restaurant.
        cus_access: Street intersection used to reach the customer.
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider or None.
        start_time: Tick when the order was created.
        accept_time: Tick when the rider accepted the order.
        complete_time: Tick when the order was delivered.
        distance: Route length travelled for this order in units.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Out-of-range coordinates are clamped to the map boundary.

        Args:
            res_pos: Raw restaurant point ``[x, y]``.
            cus_pos: Raw customer point ``[x, y]``.

        Raises:
            ValueError: If a point is malformed or not numeric.
        """
        rx, ry = validate_point(res_pos)
        cx, cy = validate_point(cus_pos)
        self.id = _next_order_id()
        self.res_pos: Point = to_grid_center(rx, ry)
        self.cus_pos: Point = to_grid_center(cx, cy)
        self.res_access: Point = access_point(self.res_pos)
        self.cus_access: Point = access_point(self.cus_pos)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = globalvar.current_tick()
        self.accept_time = None
        self.complete_time = None
        self.distance = 0

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and credit the delivery fee.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = STATUS_COMPLETED
        self.complete_time = tick
        fee = int(globalvar.config_value("delivery_fee"))
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)

    def ticks_taken(self):
        """Return the number of ticks from acceptance to delivery.

        Returns:
            The tick count, or None if the order is not completed.
        """
        if self.accept_time is None or self.complete_time is None:
            return None
        return self.complete_time - self.accept_time

    def efficiency(self) -> float:
        """Return delivery efficiency as distance units per tick.

        Returns:
            The efficiency, or 0.0 if the order is not completed.
        """
        ticks = self.ticks_taken()
        if not ticks:
            return 0.0
        return self.distance / ticks

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            A dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "res_access": list(self.res_access),
            "cus_access": list(self.cus_access),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "accept_time": self.accept_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary produced by ``to_dict``.

        Args:
            data: Serialised order data.

        Returns:
            The reconstructed order.

        Raises:
            ValueError: If required fields are missing or malformed.
        """
        try:
            obj = cls.__new__(cls)
            obj.id = int(data["id"])
            obj.res_pos = tuple(data["res_pos"])
            obj.cus_pos = tuple(data["cus_pos"])
            obj.res_access = tuple(data["res_access"])
            obj.cus_access = tuple(data["cus_access"])
            obj.status = str(data["status"])
            obj.rider_id = data.get("rider_id")
            obj.start_time = int(data.get("start_time", 0))
            obj.accept_time = data.get("accept_time")
            obj.complete_time = data.get("complete_time")
            obj.distance = int(data.get("distance", 0))
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Malformed order record: {exc}") from exc
        return obj
