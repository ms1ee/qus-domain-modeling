"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``
input. Coordinates are converted to the top-left corner of their grid cell.

Order status values:
    "pending"    - created, not yet assigned to a rider;
    "assigned"   - queued on a rider, not yet started;
    "picking_up" - rider is heading to the restaurant;
    "delivering" - rider is heading to the customer;
    "completed"  - delivered; kept as delivery history.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value
from path_planner import manhattan, normalize_point

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_id_counter = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        restaurant_pos: Snapped (x, y) of the restaurant.
        customer_pos: Snapped (x, y) of the customer.
        status: One of the STATUS_* values.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick of delivery, or None.
        distance: Manhattan distance restaurant -> customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Restaurant (x, y) as entered by the user.
            cus_pos: Customer (x, y) as entered by the user.
        """
        self.id: int = next(_id_counter)
        self.restaurant_pos: Tuple[int, int] = normalize_point(res_pos)
        self.customer_pos: Tuple[int, int] = normalize_point(cus_pos)
        self.restaurant_x, self.restaurant_y = self.restaurant_pos
        self.customer_x, self.customer_y = self.customer_pos
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = get_value("simulated_time", 0)
        self.completion_time: Optional[int] = None
        self.distance: float = float(
            manhattan(self.restaurant_pos, self.customer_pos))

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider and mark it as queued.

        Args:
            rider_id: The rider's unique identifier.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(f"Order {self.id} cannot be assigned from "
                             f"status '{self.status}'")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, time: int) -> None:
        """Mark the order as delivered at the given tick."""
        self.status = STATUS_COMPLETED
        self.completion_time = time

    @property
    def elapsed(self) -> Optional[int]:
        """Ticks taken from creation to delivery, or None if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency: distance units per tick, or None if unfinished."""
        elapsed = self.elapsed
        if elapsed is None:
            return None
        return self.distance / max(1, elapsed)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
        }
