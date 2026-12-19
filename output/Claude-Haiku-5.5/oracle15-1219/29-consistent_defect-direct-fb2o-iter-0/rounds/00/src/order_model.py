"""Order data model: coordinates, lifecycle state and delivery statistics."""

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner, to_cell_origin

logger = logging.getLogger("dispatch.order")

COORD_MIN = 0
COORD_MAX = 1000

Point = Tuple[int, int]


def _validate_point(point: Sequence[Any]) -> Point:
    """Validate an ``(x, y)`` pair of integers within the accepted range.

    Raises:
        ValueError: If the point is malformed, non-integer or out of range.
    """
    if len(point) != 2:
        raise ValueError("a point must have exactly two coordinates")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("coordinates must be integers")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}")
    return int(x), int(y)


def _current_tick() -> int:
    """Return the current simulation tick."""
    return globalvar.get_value("tick") or 0


def _next_order_id() -> int:
    """Return a new unique order id and persist the counter."""
    counter = (globalvar.get_value("order_id_counter") or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


def _lookup_rider(rider_id: int) -> Optional[Any]:
    """Find a rider object in the global rider list by id."""
    for rider in globalvar.get_value("riders") or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order.

    Input coordinates are converted to the top-left corner of their grid
    cell, so ``res_pos`` and ``cus_pos`` always lie on street intersections.

    Attributes:
        id: Unique order number.
        input_restaurant / input_customer: Raw coordinates as entered.
        res_pos: Restaurant grid position (cell origin).
        cus_pos: Customer grid position (cell origin).
        status: ``"pending"``, ``"assigned"``, ``"delivering"`` or ``"completed"``.
        rider_id: Id of the assigned rider, or ``None``.
        start_tick, assigned_tick, pickup_tick, finish_tick: Lifecycle ticks.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant ``(x, y)`` in the 0-1000 input range.
            cus_pos: Customer ``(x, y)`` in the 0-1000 input range.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        raw_res = _validate_point(res_pos)
        raw_cus = _validate_point(cus_pos)
        self.id = _next_order_id()
        self.input_restaurant = raw_res
        self.input_customer = raw_cus
        self.res_pos: Point = (to_cell_origin(raw_res[0]), to_cell_origin(raw_res[1]))
        self.cus_pos: Point = (to_cell_origin(raw_cus[0]), to_cell_origin(raw_cus[1]))
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_tick = _current_tick()
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.finish_tick: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        logger.info("Order %d created: res=%s cus=%s", self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        The rider is then notified so it can transition to PICKING_UP if idle.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is completed or the rider does not exist.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        rider = _lookup_rider(rider_id)
        if rider is None:
            raise ValueError(f"unknown rider id {rider_id}")
        self.rider_id = rider.rider_id
        self.status = "assigned"
        self.assigned_tick = _current_tick()
        rider.orders.append(self)
        rider.accept_order(self)
        logger.info("Order %d assigned to rider %d", self.id, rider.rider_id)

    def mark_picked_up(self, tick: int) -> None:
        """Mark that the rider has collected the food from the restaurant."""
        self.pickup_tick = tick
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record the completion time."""
        self.finish_tick = tick
        self.status = "completed"
        logger.info("Order %d completed at tick %d", self.id, tick)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between creation and completion, or ``None`` if unfinished."""
        if self.finish_tick is None:
            return None
        return self.finish_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance units per tick, or ``None``."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "input_restaurant": list(self.input_restaurant),
            "input_customer": list(self.input_customer),
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "finish_tick": self.finish_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
