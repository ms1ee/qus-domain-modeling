"""Order data model."""

from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value, set_value
from path_planner import MAP_SIZE, cell_center, manhattan

Point = Tuple[int, int]


def _next_order_id() -> int:
    """Return a new unique order identifier."""
    counter = int(get_value("order_id_counter", 0)) + 1
    set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell centre.
        cus_pos: Customer grid-cell centre.
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider or None.
        start_time: Tick at which the order was created.
        complete_time: Tick at which delivery finished, or None.
        time_taken: Ticks between creation and completion, or None.
        distance_travelled: Unit steps travelled while serving this order.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert its coordinates to grid centres.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in range 0-800.
            cus_pos: ``(customer_x, customer_y)`` in range 0-800.

        Raises:
            ValueError: If a coordinate is outside the map.
        """
        for value in list(res_pos) + list(cus_pos):
            if not isinstance(value, int) or not 0 <= value <= MAP_SIZE:
                raise ValueError(f"invalid coordinate {value!r}")
        self.raw_restaurant: Point = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer: Point = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos: Point = cell_center(*self.raw_restaurant)
        self.cus_pos: Point = cell_center(*self.raw_customer)
        self.id: int = _next_order_id()
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(get_value("tick", 0))
        self.complete_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance_travelled: int = 0

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and record its timing.

        Args:
            tick: Current simulation tick.
        """
        self.status = "completed"
        self.complete_time = tick
        self.time_taken = max(0, tick - self.start_time)

    @property
    def direct_distance(self) -> int:
        """Manhattan distance between restaurant and customer cell centres."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def efficiency(self) -> Optional[float]:
        """Direct distance divided by ticks taken, or None if unfinished."""
        if not self.time_taken:
            return None
        return round(self.direct_distance / self.time_taken, 3)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance_travelled": self.distance_travelled,
        }
