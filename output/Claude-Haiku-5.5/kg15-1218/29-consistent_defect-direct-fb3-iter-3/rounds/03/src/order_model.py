"""Order data model for the food delivery dispatch simulator.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]`` (range 0-1000 accepted, 0-800 is the map).  Input
coordinates are snapped to the top-left corner of their grid cell.
"""

import itertools
import logging
from typing import Any, Dict, Sequence, Tuple

import globalvar

logger = logging.getLogger(__name__)

GRID_SIZE = 100
MAP_MAX = 800
INPUT_MIN = 0
INPUT_MAX = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_id_sequence = itertools.count(1)


def validate_coordinate(value: Any) -> int:
    """Validate a single coordinate value.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer.

    Raises:
        TypeError: If ``value`` is not an integer.
        ValueError: If ``value`` is outside ``0-1000``.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not INPUT_MIN <= value <= INPUT_MAX:
        raise ValueError(
            f"coordinate {value} out of range {INPUT_MIN}-{INPUT_MAX}"
        )
    return value


def to_grid_point(x: int, y: int) -> Point:
    """Snap a coordinate pair to the top-left corner of its grid cell.

    Coordinates beyond the 800-unit map are clamped to the map edge.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        Grid point ``(gx, gy)`` with both values multiples of 100.
    """
    gx = min((int(x) // GRID_SIZE) * GRID_SIZE, MAP_MAX)
    gy = min((int(y) // GRID_SIZE) * GRID_SIZE, MAP_MAX)
    return gx, gy


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0) or 0)


def reserve_order_ids(max_id: int) -> None:
    """Ensure newly created orders receive ids greater than ``max_id``.

    Args:
        max_id: Highest order id already in use.
    """
    global _id_sequence
    _id_sequence = itertools.count(max_id + 1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant: Grid point ``(x, y)`` of the restaurant (alias ``res_pos``).
        customer: Grid point ``(x, y)`` of the customer (alias ``cus_pos``).
        status: ``"pending"``, ``"assigned"`` or ``"completed"``.
        rider_id: Id of the assigned rider, or None.
        picked_up: True once the rider reached the restaurant.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        completed_tick: Tick at which the order was delivered.
        efficiency: Distance covered per tick during delivery.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Raises:
            ValueError: If a position does not contain two coordinates or
                a coordinate is out of range.
            TypeError: If a coordinate is not an integer.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("an order needs restaurant [x, y] and customer [x, y]")
        rx, ry = (validate_coordinate(v) for v in res_pos)
        cx, cy = (validate_coordinate(v) for v in cus_pos)

        self.id: int = next(_id_sequence)
        self.restaurant: Point = to_grid_point(rx, ry)
        self.customer: Point = to_grid_point(cx, cy)
        self.status: str = STATUS_PENDING
        self.rider_id = None
        self.picked_up: bool = False
        self.start_tick: int = _current_tick()
        self.assigned_tick = None
        self.completed_tick = None
        self.efficiency = None

    @property
    def res_pos(self) -> Point:
        """Alias of ``restaurant``."""
        return self.restaurant

    @property
    def cus_pos(self) -> Point:
        """Alias of ``customer``."""
        return self.customer

    @property
    def distance(self) -> int:
        """Street distance between restaurant and customer."""
        return abs(self.restaurant[0] - self.customer[0]) + abs(
            self.restaurant[1] - self.customer[1]
        )

    @property
    def time_taken(self):
        """Ticks from order creation to delivery, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to the rider with id ``rider_id``.

        The order is appended to the rider's ``orders`` list, the rider's
        state is updated and an ``accepted_order`` log entry is recorded.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            LookupError: If no rider with that id exists.
            ValueError: If the order is already completed or assigned.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order #{self.id} is already completed")
        if self.status == STATUS_ASSIGNED:
            raise ValueError(f"order #{self.id} is already assigned")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise LookupError(f"rider #{rider_id} does not exist")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _current_tick()
        rider.accept_order(self)
        logger.info("Order #%s assigned to rider #%s", self.id, rider_id)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion time and efficiency.

        Args:
            tick: Tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        elapsed = max(self.time_taken or 0, 1)
        self.efficiency = round(self.distance / elapsed, 2)
        logger.info("Order #%s completed at tick %s", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "picked_up": self.picked_up,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "efficiency": self.efficiency,
        }

    @classmethod
    def restore(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from the dictionary produced by ``to_dict``.

        Args:
            data: Serialised order data.

        Returns:
            The reconstructed Order.
        """
        obj = cls.__new__(cls)
        obj.id = int(data["id"])
        obj.restaurant = tuple(data["restaurant"])
        obj.customer = tuple(data["customer"])
        obj.status = data.get("status", STATUS_PENDING)
        obj.rider_id = data.get("rider_id")
        obj.picked_up = bool(data.get("picked_up", False))
        obj.start_tick = int(data.get("start_tick", 0))
        obj.assigned_tick = data.get("assigned_tick")
        obj.completed_tick = data.get("completed_tick")
        obj.efficiency = data.get("efficiency")
        return obj

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, restaurant={self.restaurant}, "
            f"customer={self.customer}, status={self.status!r})"
        )
