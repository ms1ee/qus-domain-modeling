"""Order data model: validation, grid snapping and lifecycle bookkeeping.

Order lifecycle statuses:
    pending -> assigned -> picking_up -> delivering -> completed
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_MAX = 800
GRID_UNIT = 100
Point = Tuple[int, int]


def snap_to_grid(value: int) -> int:
    """Return the top-left corner of the grid cell containing ``value``.

    Values are clamped into the 0-800 map range first.

    Args:
        value: Coordinate in map units.

    Returns:
        The snapped coordinate (a multiple of 100 in 0-800).
    """
    clamped = min(max(int(value), 0), MAP_MAX)
    return (clamped // GRID_UNIT) * GRID_UNIT


def _now() -> int:
    """Return the current simulation tick."""
    return int(globalvar.get_value("tick", 0) or 0)


def _next_order_id() -> int:
    """Issue a new unique order ID and persist the counter."""
    new_id = int(globalvar.get_value("order_counter", 0) or 0) + 1
    globalvar.set_value("order_counter", new_id)
    return new_id


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid position ``(x, y)``.
        cus_pos: Customer grid position ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        created_tick: Tick when the order was created.
        assigned_tick: Tick when the order was assigned, or None.
        pickup_tick: Tick when the rider reached the restaurant, or None.
        completed_tick: Tick when the delivery finished, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, each in 0-800.
            cus_pos: ``(x, y)`` customer location, each in 0-800.

        Raises:
            ValueError: If a coordinate is out of range or malformed.
            TypeError: If a coordinate is not an integer.
        """
        self.res_pos = self._normalize(res_pos, "restaurant")
        self.cus_pos = self._normalize(cus_pos, "customer")
        self.id = _next_order_id()
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.created_tick = _now()
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None

    @staticmethod
    def _normalize(pos: Sequence[int], label: str) -> Point:
        """Validate a raw coordinate pair and snap it to the grid."""
        if len(pos) != 2:
            raise ValueError(f"{label} position must have exactly 2 coordinates")
        snapped = []
        for value in pos:
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{label} coordinate {value!r} must be an integer")
            if not 0 <= value <= MAP_MAX:
                raise ValueError(
                    f"{label} coordinate {value} out of range 0-{MAP_MAX}")
            snapped.append(snap_to_grid(value))
        return (snapped[0], snapped[1])

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer."""
        return (abs(self.res_pos[0] - self.cus_pos[0])
                + abs(self.res_pos[1] - self.cus_pos[1]))

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance per tick, or None if unavailable."""
        taken = self.time_taken
        if taken is None or taken <= 0:
            return None
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of an existing rider in the global rider list.

        Raises:
            ValueError: If the order is not pending.
            KeyError: If no rider with ``rider_id`` exists.
        """
        if self.status != "pending":
            raise ValueError(f"order {self.id} is already {self.status}")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise KeyError(f"rider {rider_id} not found")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = _now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "completed_tick": self.completed_tick,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from ``to_dict`` output without issuing new IDs."""
        obj = cls.__new__(cls)
        obj.id = int(data["id"])
        obj.res_pos = (int(data["res_pos"][0]), int(data["res_pos"][1]))
        obj.cus_pos = (int(data["cus_pos"][0]), int(data["cus_pos"][1]))
        obj.status = str(data["status"])
        obj.rider_id = data.get("rider_id")
        obj.created_tick = int(data["created_tick"])
        obj.assigned_tick = data.get("assigned_tick")
        obj.pickup_tick = data.get("pickup_tick")
        obj.completed_tick = data.get("completed_tick")
        return obj
