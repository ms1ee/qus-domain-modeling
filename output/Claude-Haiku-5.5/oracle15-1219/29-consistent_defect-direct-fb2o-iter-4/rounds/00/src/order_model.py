"""Order data model.

An order is created from user coordinates ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Its locations are snapped to the top-left corner
of their grid cells.
"""

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner, snap_to_grid

logger = logging.getLogger("dispatch.order")

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)

MAX_INPUT_COORDINATE = 1000


def _validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a two-integer coordinate pair.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        The point as an ``(int, int)`` tuple.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if point is None or len(point) != 2:
        raise ValueError(f"{label} location must have exactly 2 coordinates")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinate {value!r} is not an integer")
        if not 0 <= value <= MAX_INPUT_COORDINATE:
            raise ValueError(
                f"{label} coordinate {value} out of range 0-{MAX_INPUT_COORDINATE}"
            )
        values.append(value)
    return values[0], values[1]


def _next_order_id() -> int:
    """Increment and return the global order ID counter."""
    next_id = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", next_id)
    return next_id


def find_rider_in_registry(rider_id: int) -> Optional[Any]:
    """Look up a rider by ID in the global rider list.

    Args:
        rider_id: Identifier of the rider.

    Returns:
        The matching ``Rider`` or ``None``.
    """
    for rider in globalvar.get_value("riders", []) or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of ``created``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or ``None``.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        complete_tick: Tick at which the order was delivered.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-1000.
            cus_pos: Customer ``(x, y)`` in the range 0-1000.

        Raises:
            ValueError: If either location is malformed or out of range.
        """
        raw_res = _validate_point(res_pos, "restaurant")
        raw_cus = _validate_point(cus_pos, "customer")
        self.id: int = _next_order_id()
        self.raw_res_pos: Tuple[int, int] = raw_res
        self.raw_cus_pos: Tuple[int, int] = raw_cus
        self.res_pos: Tuple[int, int] = snap_to_grid(*raw_res)
        self.cus_pos: Tuple[int, int] = snap_to_grid(*raw_cus)
        self.status: str = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(globalvar.get_value("tick", 0))
        self.assigned_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        logger.debug("Created order %s", self.id)

    @classmethod
    def from_list(cls, coords: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four integers.

        Returns:
            A new ``Order``.

        Raises:
            ValueError: If the list does not contain exactly four valid values.
        """
        if coords is None or len(coords) != 4:
            raise ValueError("order coordinates must contain exactly 4 integers")
        return cls((coords[0], coords[1]), (coords[2], coords[3]))

    @property
    def distance(self) -> int:
        """Grid (Manhattan) distance from restaurant to customer."""
        return PathPlanner.route_length([self.res_pos, self.cus_pos])

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or ``None`` if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance per tick, or ``None`` if unavailable."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def is_active(self) -> bool:
        """Return True if the order is assigned and not yet completed."""
        return self.status in ACTIVE_STATUSES

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to the rider's order list.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the order has already been assigned or completed.
            LookupError: If no rider with ``rider_id`` exists.
        """
        if self.status != STATUS_CREATED:
            raise ValueError(f"Order #{self.id} is already {self.status}")
        rider = find_rider_in_registry(rider_id)
        if rider is None:
            raise LookupError(f"Rider #{rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = int(globalvar.get_value("tick", 0))
        logger.info("Order #%s assigned to rider #%s", self.id, rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, status={self.status!r}, rider_id={self.rider_id}, "
            f"res={self.res_pos}, cus={self.cus_pos})"
        )
