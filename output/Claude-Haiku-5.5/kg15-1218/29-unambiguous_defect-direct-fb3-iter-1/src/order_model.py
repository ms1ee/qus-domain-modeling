"""Order data model: coordinate conversion, lifecycle, and bookkeeping."""

from typing import Optional, Tuple

import globalvar
from path_planner import MAP_SIZE, PathPlanner

Point = Tuple[int, int]


def _validate_point(point) -> Point:
    """Validate an ``(x, y)`` pair of integers in the 0-800 range.

    Args:
        point: Sequence of two values.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"point must have 2 coordinates, got {point!r}")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        res_pos, cus_pos: Grid cell centers of the restaurant and customer.
        restaurant_access, customer_access: Street points used for routing.
        status: "created", "assigned", "picking_up", "delivering", "completed".
        rider_id: ID of the assigned rider, or None.
        picked_up: True once the rider reached the restaurant.
        start_time: Tick at which the order was created.
        finish_time: Tick at which the order was completed, or None.
        distance: Street distance from restaurant to customer (units).
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create and register an order.

        Args:
            res_pos: ``[x, y]`` restaurant coordinates (0-800).
            cus_pos: ``[x, y]`` customer coordinates (0-800).

        Raises:
            ValueError: If a coordinate is not an integer in range.
        """
        raw_res = _validate_point(res_pos)
        raw_cus = _validate_point(cus_pos)

        counter = (globalvar.get_value("order_counter") or 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.raw_res_pos: Point = raw_res
        self.raw_cus_pos: Point = raw_cus
        self.res_pos: Point = PathPlanner.snap_point(*raw_res)
        self.cus_pos: Point = PathPlanner.snap_point(*raw_cus)
        self.restaurant_access: Point = PathPlanner.access_point(self.res_pos)
        self.customer_access: Point = PathPlanner.access_point(self.cus_pos)

        length = PathPlanner.path_length(self.restaurant_access, self.customer_access)
        if length < 0:
            length = abs(self.restaurant_access[0] - self.customer_access[0]) + abs(
                self.restaurant_access[1] - self.customer_access[1]
            )
        self.distance: int = length

        self.status = "created"
        self.rider_id: Optional[int] = None
        self.picked_up = False
        self.start_time: int = globalvar.get_value("time") or 0
        self.finish_time: Optional[int] = None

        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(self)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: ID of the assigned rider.
        """
        self.rider_id = rider_id
        if self.status == "created":
            self.status = "assigned"

    def mark_pickup_started(self) -> None:
        """Mark that the rider is travelling to the restaurant."""
        if not self.picked_up:
            self.status = "picking_up"

    def mark_picked_up(self) -> None:
        """Mark that the rider has collected the food."""
        self.picked_up = True
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Simulated tick of delivery.
        """
        self.status = "completed"
        self.finish_time = tick

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.finish_time is None:
            return None
        return self.finish_time - self.start_time

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in street units per tick (0 if unfinished)."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return self.distance / taken

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "finish_time": self.finish_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
