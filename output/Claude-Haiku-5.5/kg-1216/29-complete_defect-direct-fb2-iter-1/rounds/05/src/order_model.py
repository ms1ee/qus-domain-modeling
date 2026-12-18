"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with integer coordinates in the range 0-800. Coordinates are
converted to grid cell centers on creation.
"""

from typing import Any, Dict, Optional, Tuple

import globalvar
from path_planner import MAP_SIZE, PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _current_tick() -> int:
    """Return the current simulated time."""
    return int(globalvar.get_value("tick", 0) or 0)


def _next_order_id() -> int:
    """Allocate the next unique order ID from the global counter."""
    counter = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell center.
        cus_pos: Customer grid cell center.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick when the order was created.
        pickup_tick: Tick when the rider collected the food.
        completion_tick: Tick when the order was delivered.
        distance: Manhattan distance between restaurant and customer centers.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant coordinates, integers 0-800.
            cus_pos: (x, y) customer coordinates, integers 0-800.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        self.raw_res_pos = self._validate_point(res_pos, "restaurant")
        self.raw_cus_pos = self._validate_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.res_pos = PathPlanner.to_cell_center(*self.raw_res_pos)
        self.cus_pos = PathPlanner.to_cell_center(*self.raw_cus_pos)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick = _current_tick()
        self.pickup_tick: Optional[int] = None
        self.completion_tick: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)

    @staticmethod
    def _validate_point(point: Any, label: str) -> Tuple[int, int]:
        """Validate an (x, y) integer coordinate pair.

        Args:
            point: Candidate coordinate pair.
            label: Name used in error messages.

        Returns:
            Validated tuple of ints.

        Raises:
            ValueError: On malformed or out-of-range input.
        """
        try:
            x, y = point
        except (TypeError, ValueError):
            raise ValueError(f"{label} position must be an (x, y) pair")
        validated = []
        for value in (x, y):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{label} coordinates must be integers")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"{label} coordinate {value} out of range 0-{MAP_SIZE}")
            validated.append(value)
        return (validated[0], validated[1])

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, tick: int) -> None:
        """Mark the food as collected from the restaurant.

        Args:
            tick: Current simulated time.
        """
        self.pickup_tick = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered to the customer.

        Args:
            tick: Current simulated time.
        """
        self.completion_tick = tick
        self.status = STATUS_COMPLETED

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completion_tick is None:
            return None
        return self.completion_tick - self.start_tick

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a dictionary.

        Returns:
            Dictionary representation of the order.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "completion_tick": self.completion_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
        }
