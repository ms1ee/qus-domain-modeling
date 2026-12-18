"""Order data model.

An order is described by the user input format
``[restaurant_x, restaurant_y, customer_x, customer_y]`` with integer
coordinates in the range 0-800. Coordinates are stored both as the raw input
and as the converted grid cell centre points.
"""

import logging
from typing import Optional, Sequence

import globalvar
from grid import is_valid_coordinate, manhattan, to_grid_point

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_COMPLETED = "completed"

logger = logging.getLogger(__name__)


def _next_order_id() -> int:
    """Return the next unique order identifier from the global counter."""
    counter = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


def _validate_position(position: Sequence[int], label: str):
    """Validate an ``(x, y)`` pair and return it as a tuple of ints.

    Raises:
        ValueError: If the pair is malformed or out of range.
    """
    if len(position) != 2:
        raise ValueError(f"{label} position must contain exactly two values")
    x, y = position
    if not is_valid_coordinate(x) or not is_valid_coordinate(y):
        raise ValueError(
            f"{label} coordinates must be integers between 0 and 800, got ({x}, {y})"
        )
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant (x, y) as entered by the user.
        raw_customer: Customer (x, y) as entered by the user.
        restaurant: Restaurant grid cell centre point.
        customer: Customer grid cell centre point.
        distance: Manhattan distance between restaurant and customer.
        status: One of "pending", "assigned", "completed".
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Simulation tick when the order was created.
        assigned_tick: Simulation tick when the order was assigned.
        completed_tick: Simulation tick when delivery finished.
        settled: True once the order fee has been credited to funds.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int], start_tick: int = 0) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant (x, y) in the range 0-800.
            cus_pos: Customer (x, y) in the range 0-800.
            start_tick: Simulation tick at creation time.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        self.raw_restaurant = _validate_position(res_pos, "restaurant")
        self.raw_customer = _validate_position(cus_pos, "customer")
        self.id = _next_order_id()
        self.restaurant = to_grid_point(*self.raw_restaurant)
        self.customer = to_grid_point(*self.raw_customer)
        self.distance = manhattan(self.restaurant, self.customer)
        self.status = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick = int(start_tick)
        self.assigned_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.settled = False
        logger.info("Order %d created: %s -> %s", self.id, self.raw_restaurant, self.raw_customer)

    @classmethod
    def from_list(cls, values: Sequence[int], start_tick: int = 0) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        if len(values) != 4:
            raise ValueError("order requires exactly four integers")
        return cls((values[0], values[1]), (values[2], values[3]), start_tick)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at simulation tick ``tick``."""
        self.status = ORDER_COMPLETED
        self.completed_tick = int(tick)
        logger.info("Order %d completed at tick %d", self.id, tick)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between creation and completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in distance units per tick, or None."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
        }
