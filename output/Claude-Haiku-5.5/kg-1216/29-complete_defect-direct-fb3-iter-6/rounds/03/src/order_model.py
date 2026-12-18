"""Order data model and coordinate conversion utilities.

User supplied coordinates are integers in the range 0-800. Every order
location is converted to the centre of the 100x100 grid cell that contains
it using ``center = (value // 100) * 100 + 50``. Cell indices are clamped to
the 8x8 grid so that the boundary value 800 maps to the last cell.
"""

from __future__ import annotations

import logging
from typing import Any, Sequence

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
MIN_COORD = 0
MAX_COORD = MAP_SIZE

BASE_DELIVERY_FEE = 60
DISTANCE_FEE_DIVISOR = 20

_next_order_id = 1


def _allocate_order_id() -> int:
    """Return a new unique order identifier.

    Returns:
        The next integer order ID (starting at 1).
    """
    global _next_order_id
    order_id = _next_order_id
    _next_order_id += 1
    return order_id


def sync_order_id_counter(max_used_id: int) -> None:
    """Ensure future order IDs are larger than ``max_used_id``.

    Args:
        max_used_id: Largest order ID already in use (e.g. after loading).
    """
    global _next_order_id
    if max_used_id >= _next_order_id:
        _next_order_id = max_used_id + 1


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the 0-800 map range.

    Args:
        value: Candidate coordinate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{name} must be between {MIN_COORD} and {MAX_COORD}, got {value}"
        )
    return value


def grid_index(x: int, y: int) -> tuple[int, int]:
    """Return the 8x8 grid cell index (column, row) containing a point.

    Args:
        x: X coordinate in the 0-800 range.
        y: Y coordinate in the 0-800 range.

    Returns:
        Tuple ``(gx, gy)`` with each value in 0-7.

    Raises:
        ValueError: If a coordinate is invalid.
    """
    x = validate_coordinate(x, "x")
    y = validate_coordinate(y, "y")
    return (
        min(x // CELL_SIZE, GRID_CELLS - 1),
        min(y // CELL_SIZE, GRID_CELLS - 1),
    )


def to_cell_center(x: int, y: int) -> tuple[int, int]:
    """Convert a raw coordinate into the centre point of its grid cell.

    Args:
        x: X coordinate in the 0-800 range.
        y: Y coordinate in the 0-800 range.

    Returns:
        Tuple ``(center_x, center_y)`` such that each value is ``n * 100 + 50``.

    Raises:
        ValueError: If a coordinate is invalid.
    """
    gx, gy = grid_index(x, y)
    return (gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2)


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        input_restaurant: Raw restaurant coordinate as entered by the user.
        input_customer: Raw customer coordinate as entered by the user.
        res_pos: Restaurant grid-cell centre ``(x, y)``.
        cus_pos: Customer grid-cell centre ``(x, y)``.
        status: One of the status constants (``"completed"`` after delivery).
        rider_id: ID of the assigned rider, or ``None``.
        start_tick: Simulated tick when the order was created.
        picked_up_tick: Tick when the rider arrived at the restaurant.
        complete_tick: Tick when the order was delivered.
        distance: Manhattan distance between restaurant and customer centres.
        time_taken: Ticks from creation to delivery.
        efficiency: Distance covered per tick (units/tick) after delivery.
        fee_settled: True once the delivery fee has been credited to funds.
    """

    CREATED = "created"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_tick: int = 0,
        order_id: int | None = None,
    ) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Restaurant raw coordinate ``(x, y)`` in 0-800.
            cus_pos: Customer raw coordinate ``(x, y)`` in 0-800.
            start_tick: Simulated tick at creation time.
            order_id: Optional explicit ID (used when restoring state).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        restaurant = self._pair(res_pos, "restaurant")
        customer = self._pair(cus_pos, "customer")
        self.id = order_id if order_id is not None else _allocate_order_id()
        self.input_restaurant = restaurant
        self.input_customer = customer
        self.res_pos = to_cell_center(*restaurant)
        self.cus_pos = to_cell_center(*customer)
        self.status = self.CREATED
        self.rider_id: int | None = None
        self.start_tick = int(start_tick)
        self.picked_up_tick: int | None = None
        self.complete_tick: int | None = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: int | None = None
        self.efficiency: float | None = None
        self.fee_settled = False

    @staticmethod
    def _pair(pos: Sequence[int], label: str) -> tuple[int, int]:
        """Validate a two element coordinate sequence.

        Args:
            pos: Sequence expected to contain ``x`` and ``y``.
            label: Location label for error messages.

        Returns:
            Validated ``(x, y)`` tuple.

        Raises:
            ValueError: If the sequence length or values are invalid.
        """
        if len(pos) != 2:
            raise ValueError(f"{label} location needs 2 coordinates, got {len(pos)}")
        return (
            validate_coordinate(pos[0], f"{label} x"),
            validate_coordinate(pos[1], f"{label} y"),
        )

    @classmethod
    def from_input(cls, coords: Sequence[int], start_tick: int = 0) -> "Order":
        """Create an order from the four-element user input format.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
            start_tick: Simulated tick at creation time.

        Returns:
            A new ``Order`` instance.

        Raises:
            ValueError: If the input does not have four valid coordinates.
        """
        if len(coords) != 4:
            raise ValueError(f"Expected 4 coordinates, got {len(coords)}")
        return cls((coords[0], coords[1]), (coords[2], coords[3]), start_tick=start_tick)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being collected from the restaurant."""
        self.status = self.PICKING_UP

    def mark_delivering(self, tick: int) -> None:
        """Mark the order as picked up and en route to the customer.

        Args:
            tick: Simulated tick of the pickup.
        """
        self.status = self.DELIVERING
        self.picked_up_tick = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute efficiency metrics.

        Args:
            tick: Simulated tick of the delivery.
        """
        self.status = self.COMPLETED
        self.complete_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info("Order %s completed at tick %s", self.id, tick)

    def is_active(self) -> bool:
        """Return True if the order has not been delivered yet."""
        return self.status != self.COMPLETED

    def delivery_fee(self) -> int:
        """Return the fee credited to system funds upon delivery.

        Returns:
            ``BASE_DELIVERY_FEE + distance // DISTANCE_FEE_DIVISOR``.
        """
        return BASE_DELIVERY_FEE + self.distance // DISTANCE_FEE_DIVISOR

    def to_dict(self) -> dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary representation of the order.
        """
        return {
            "id": self.id,
            "input_restaurant": list(self.input_restaurant),
            "input_customer": list(self.input_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "picked_up_tick": self.picked_up_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "fee_settled": self.fee_settled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary produced by ``to_dict``.

        Args:
            data: Serialised order data.

        Returns:
            A restored ``Order`` instance.
        """
        order = cls(
            data["input_restaurant"],
            data["input_customer"],
            start_tick=int(data.get("start_tick", 0)),
            order_id=int(data["id"]),
        )
        order.status = data.get("status", cls.CREATED)
        order.rider_id = data.get("rider_id")
        order.picked_up_tick = data.get("picked_up_tick")
        order.complete_tick = data.get("complete_tick")
        order.time_taken = data.get("time_taken")
        order.efficiency = data.get("efficiency")
        order.fee_settled = bool(data.get("fee_settled", False))
        sync_order_id_counter(order.id)
        return order

    def __repr__(self) -> str:
        """Return a concise debugging representation."""
        return (
            f"Order(id={self.id}, status={self.status!r}, "
            f"res={self.res_pos}, cus={self.cus_pos}, rider={self.rider_id})"
        )
