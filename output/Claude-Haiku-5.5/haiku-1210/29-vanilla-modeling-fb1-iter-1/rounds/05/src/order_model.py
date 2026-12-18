"""Order data model.

An order stores the restaurant (pickup) and customer (delivery) points,
converted to the centres of their grid cells, plus lifecycle data.
"""

import itertools
import math
from typing import Any, Dict, Optional, Sequence

from grid import MAP_SIZE, Point, to_cell_center

_order_ids = itertools.count(1)


def reset_order_ids(start: int = 1) -> None:
    """Restart the order ID sequence.

    Args:
        start: First ID to hand out for the next created order.
    """
    global _order_ids
    _order_ids = itertools.count(start)


class Order:
    """A food delivery order from a restaurant to a customer."""

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_COMPLETED = "completed"

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_time: int = 0,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in range 0-800.
            cus_pos: ``(customer_x, customer_y)`` in range 0-800.
            start_time: Tick at which the order was created.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        res = self._parse_point(res_pos, "restaurant")
        cus = self._parse_point(cus_pos, "customer")
        self.id: int = next(_order_ids)
        self.raw_restaurant: Point = res
        self.raw_customer: Point = cus
        self.restaurant_x, self.restaurant_y = to_cell_center(*res)
        self.customer_x, self.customer_y = to_cell_center(*cus)
        self.start_time: int = int(start_time)
        self.completion_time: Optional[int] = None
        self.distance: float = self._euclidean(
            self.restaurant_pos, self.customer_pos
        )
        self.status: str = self.STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    @staticmethod
    def _euclidean(a: Point, b: Point) -> float:
        """Return the Euclidean distance between two points."""
        return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)

    @staticmethod
    def _parse_point(value: Sequence[int], name: str) -> Point:
        """Validate a ``(x, y)`` pair of integers in range 0-800."""
        if len(value) != 2:
            raise ValueError(f"{name} point must contain exactly 2 values")
        parsed = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int):
                raise ValueError(f"{name} coordinates must be integers")
            if not 0 <= item <= MAP_SIZE:
                raise ValueError(
                    f"{name} coordinates must be between 0 and {MAP_SIZE}"
                )
            parsed.append(item)
        return parsed[0], parsed[1]

    @property
    def restaurant_pos(self) -> Point:
        """Return the grid-centre position of the restaurant."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Point:
        """Return the grid-centre position of the customer."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with the given ID."""
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Tick at which delivery finished.
        """
        self.completion_time = int(tick)
        self.status = self.STATUS_COMPLETED
        self.time_taken = max(self.completion_time - self.start_time, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 3)
        else:
            self.efficiency = self.distance

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, status={self.status!r}, "
            f"restaurant={self.restaurant_pos}, customer={self.customer_pos})"
        )
