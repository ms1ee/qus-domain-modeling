"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` raw coordinates (0-800) which are converted to grid cell centres.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from grid_map import Location, validate_coordinate


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant: Location of the restaurant (cell centre).
        customer: Location of the customer (cell centre).
        restaurant_x: Restaurant horizontal cell-centre coordinate.
        restaurant_y: Restaurant vertical cell-centre coordinate.
        customer_x: Customer horizontal cell-centre coordinate.
        customer_y: Customer vertical cell-centre coordinate.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, if any.
        start_time: Tick when the order was created.
        pickup_time: Tick when the rider reached the restaurant.
        completion_time: Tick when the order was delivered.
        distance: Planned travel distance in map units.
        time_taken: Ticks between creation and completion.
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Raises:
            ValueError: If a coordinate is out of range or the point has the
                wrong number of elements.
            TypeError: If a coordinate is not an integer.
        """
        rx, ry = self._parse_point(res_pos, "restaurant")
        cx, cy = self._parse_point(cus_pos, "customer")
        self.id = globalvar.next_counter("order_id_counter")
        self.restaurant = Location(rx, ry)
        self.customer = Location(cx, cy)
        self.restaurant_x = self.restaurant.x
        self.restaurant_y = self.restaurant.y
        self.customer_x = self.customer.x
        self.customer_y = self.customer.y
        self.status = self.STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("current_tick", 0))
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: float = 0.0
        self.time_taken: Optional[int] = None

    @staticmethod
    def _parse_point(pos: Sequence[int], label: str) -> Tuple[int, int]:
        """Validate a raw ``(x, y)`` pair."""
        try:
            values = list(pos)
        except TypeError:
            raise TypeError(f"{label} position must be a sequence of two integers") from None
        if len(values) != 2:
            raise ValueError(f"{label} position must have exactly 2 values")
        x = validate_coordinate(values[0], f"{label}_x")
        y = validate_coordinate(values[1], f"{label}_y")
        return (x, y)

    @classmethod
    def from_list(cls, values: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the list does not contain exactly four values.
        """
        if len(values) != 4:
            raise ValueError("order requires exactly 4 integers")
        return cls((values[0], values[1]), (values[2], values[3]))

    def restaurant_pos(self) -> Tuple[int, int]:
        """Return the restaurant cell-centre position."""
        return (self.restaurant_x, self.restaurant_y)

    def customer_pos(self) -> Tuple[int, int]:
        """Return the customer cell-centre position."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def mark_picked_up(self, tick: int) -> None:
        """Record arrival at the restaurant and start delivery."""
        self.pickup_time = tick
        self.status = self.STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Simulated tick of delivery.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = self.STATUS_COMPLETED

    def is_active(self) -> bool:
        """Return True while the order has not been completed."""
        return self.status != self.STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status}, "
                f"rider={self.rider_id})")
