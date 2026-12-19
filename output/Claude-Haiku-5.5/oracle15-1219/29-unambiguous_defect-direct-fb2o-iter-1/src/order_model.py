"""Order data model.

An order consists of a restaurant (pickup) location and a customer
(delivery) location. Input coordinates are converted to street
intersections, which are the grid points used for routing.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner

_order_ids = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of created, rejected, assigned, picking_up,
            delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        created_tick, accepted_tick, picked_tick, completed_tick: Ticks at
            key lifecycle moments (None when not yet reached).
        distance_travelled: Distance moved by the rider for this order.
        planned_distance: Manhattan distance from restaurant to customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in the 0-800 range.
            cus_pos: Customer coordinates ``(x, y)`` in the 0-800 range.
        """
        self.id = next(_order_ids)
        self.res_pos: Tuple[int, int] = PathPlanner.to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos: Tuple[int, int] = PathPlanner.to_grid_point(cus_pos[0], cus_pos[1])
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.created_tick = int(globalvar.get_value("tick", 0))
        self.accepted_tick: Optional[int] = None
        self.picked_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance_travelled = 0
        self.planned_distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status in ("created", "rejected"):
            self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at the given tick."""
        self.status = "completed"
        self.completed_tick = int(tick)

    def time_taken(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def efficiency(self) -> float:
        """Return delivery efficiency as distance travelled per tick."""
        taken = self.time_taken()
        if not taken:
            return 0.0
        return round(self.distance_travelled / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "accepted_tick": self.accepted_tick,
            "picked_tick": self.picked_tick,
            "completed_tick": self.completed_tick,
            "distance_travelled": self.distance_travelled,
            "planned_distance": self.planned_distance,
        }
