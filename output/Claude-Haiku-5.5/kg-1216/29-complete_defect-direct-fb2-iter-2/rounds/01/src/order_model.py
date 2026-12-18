"""Order data model: validated coordinates, lifecycle and efficiency data."""

import itertools
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import MAP_SIZE, Point, manhattan, to_center


def validate_point(value: Sequence[int], label: str = "point") -> Point:
    """Validate an ``(x, y)`` coordinate pair.

    Args:
        value: Sequence containing exactly two integers.
        label: Human-readable name used in error messages.

    Returns:
        The validated coordinate tuple.

    Raises:
        ValueError: If the shape, type or range of the coordinates is invalid.
    """
    try:
        x, y = value
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must contain exactly two coordinates") from exc
    for name, coord in (("x", x), ("y", y)):
        if isinstance(coord, bool) or not isinstance(coord, int):
            raise ValueError(f"{label} {name} must be an integer, got {coord!r}")
        if not 0 <= coord <= MAP_SIZE:
            raise ValueError(f"{label} {name}={coord} is outside the range 0-{MAP_SIZE}")
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Raw restaurant coordinate.
        cus_pos: Raw customer coordinate.
        res_center: Grid cell centre of the restaurant.
        cus_center: Grid cell centre of the customer.
        distance: Manhattan distance between the two centres.
        status: One of created, pending, assigned, picking_up, delivering,
            completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick when the order was created.
        pickup_tick: Tick when the rider collected the food.
        complete_tick: Tick when the order was delivered.
    """

    _id_source = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            ValueError: If either coordinate pair is invalid.
        """
        self.res_pos: Point = validate_point(res_pos, "restaurant")
        self.cus_pos: Point = validate_point(cus_pos, "customer")
        self.id: int = next(Order._id_source)
        self.res_center: Point = to_center(self.res_pos)
        self.cus_center: Point = to_center(self.cus_pos)
        self.distance: int = manhattan(self.res_center, self.cus_center)
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.start_tick: int = globalvar.get_value("tick", 0)
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order has been assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        if self.status in ("created", "pending"):
            self.status = "assigned"

    def mark_picking_up(self) -> None:
        """Mark that the assigned rider is heading to the restaurant."""
        self.status = "picking_up"

    def mark_picked_up(self, tick: int) -> None:
        """Mark that the rider collected the food at the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.pickup_tick = tick
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered to the customer.

        Args:
            tick: Current simulated tick.
        """
        self.complete_tick = tick
        self.status = "completed"

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between order creation and delivery, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery distance per tick (units/tick), or None if unfinished."""
        taken = self.time_taken
        if taken is None or taken <= 0:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "restaurant_center": list(self.res_center),
            "customer_center": list(self.cus_center),
            "distance": self.distance,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
