"""Order data model.

An order is created from restaurant and customer cell-centre positions and
tracks its lifecycle: pending, assigned, picking_up, delivering, completed.
"""

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar

_ORDER_IDS = itertools.count(1)


def _validate_point(point: Sequence[Any]) -> Tuple[int, int]:
    """Convert a two-element sequence of numbers to an integer tuple.

    Raises:
        ValueError: If the sequence does not contain exactly two integers.
    """
    values = tuple(point)
    if len(values) != 2:
        raise ValueError(f"Position must have exactly 2 values, got {values!r}")
    try:
        return int(values[0]), int(values[1])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Position must contain integers, got {values!r}") from exc


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant location.
        customer_x, customer_y: Customer location.
        restaurant_pos: (x, y) tuple of the restaurant location.
        customer_pos: (x, y) tuple of the customer location.
        start_time: Simulation tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Route length in units between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
        rider_id: Identifier of the assigned rider, or None.
        status: Lifecycle status string.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order.

        Args:
            res_pos: Restaurant position ``(x, y)``.
            cus_pos: Customer position ``(x, y)``.
        """
        rx, ry = _validate_point(res_pos)
        cx, cy = _validate_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.restaurant_x = rx
        self.restaurant_y = ry
        self.customer_x = cx
        self.customer_y = cy
        self.restaurant_pos = (rx, ry)
        self.customer_pos = (cx, cy)
        self.start_time = int(globalvar.get_value("tick") or 0)
        self.completion_time = None
        self.distance = 0
        self.time_taken = None
        self.rider_id = None
        self.status = "pending"

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute its timing data.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status!r}, "
                f"restaurant={self.restaurant_pos}, customer={self.customer_pos})")
