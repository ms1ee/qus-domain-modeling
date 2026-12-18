"""Order data model.

An order is created from restaurant and customer intersections and carries
its own lifecycle status plus delivery efficiency data.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value

_id_counter = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant (pickup) point as (x, y).
        cus_pos: Customer (drop-off) point as (x, y).
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Total distance travelled by the rider for this order.
        time_taken: Ticks from creation to completion, or None.
        status: One of "pending", "assigned", "picking_up", "delivering", "completed".
        rider_id: Identifier of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an unassigned order.

        Args:
            res_pos: Restaurant point ``(x, y)``.
            cus_pos: Customer point ``(x, y)``.
        """
        self.id: int = next(_id_counter)
        self.res_pos: Tuple[int, int] = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos: Tuple[int, int] = (int(cus_pos[0]), int(cus_pos[1]))
        self.start_time: int = int(get_value("current_tick") or 0)
        self.completion_time: Optional[int] = None
        self.distance: int = 0
        self.time_taken: Optional[int] = None
        self.status: str = "pending"
        self.rider_id: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark this order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the chosen rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
