"""Order data model for the food delivery dispatch simulator."""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner

Point = Tuple[int, int]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_pos: Restaurant input coordinates ``(x, y)``.
        cus_pos: Customer input coordinates ``(x, y)``.
        res_node: Restaurant grid cell center.
        cus_node: Customer grid cell center.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was assigned.
        complete_time: Tick at which the order was delivered.
        time_taken: Ticks from assignment to delivery.
        distance: Street distance restaurant -> customer in units.
    """

    CREATED = "created"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, each 0-800.
            cus_pos: ``(x, y)`` customer location, each 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        self.res_pos = self._parse_point(res_pos, "restaurant")
        self.cus_pos = self._parse_point(cus_pos, "customer")
        Order._id_counter += 1
        self.id = Order._id_counter
        self.res_node = PathPlanner.to_grid_center(*self.res_pos)
        self.cus_node = PathPlanner.to_grid_center(*self.cus_pos)
        self.status = self.CREATED
        self.rider_id: Optional[int] = None
        self.start_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = PathPlanner.path_length(
            PathPlanner.plan(self.res_node, self.cus_node)
        )

    @staticmethod
    def _parse_point(point: Sequence[int], label: str) -> Point:
        """Validate a two-element coordinate sequence."""
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(f"{label} location must be a pair (x, y)")
        x = PathPlanner.validate_coordinate(point[0])
        y = PathPlanner.validate_coordinate(point[1])
        return x, y

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider and record the start tick.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = self.ASSIGNED
        self.start_time = int(globalvar.get_value("tick") or 0)

    def complete(self, tick: int) -> None:
        """Record delivery completion and derived efficiency metrics.

        Args:
            tick: Simulated tick at which the customer received the food.
        """
        self.complete_time = tick
        start = self.start_time if self.start_time is not None else tick
        self.time_taken = tick - start
        self.status = self.COMPLETED

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in units per tick (0.0 if not completed)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }
