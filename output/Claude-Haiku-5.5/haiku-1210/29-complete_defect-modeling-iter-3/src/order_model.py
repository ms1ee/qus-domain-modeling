"""Order data model.

An order consists of a restaurant (pickup) location and a customer
(delivery) location. User input coordinates are in the 0-800 range and are
converted to grid cell centres for routing.
"""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, cell_center

logger = logging.getLogger(__name__)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_ID_SEQUENCE = itertools.count(1)


def validate_coordinate_pair(position: Sequence[Any]) -> Tuple[int, int]:
    """Validate an ``(x, y)`` input pair.

    Args:
        position: Sequence of two integers in the range 0-800.

    Returns:
        The validated pair as a tuple of ints.

    Raises:
        ValueError: If the format, type or range is invalid.
    """
    if not isinstance(position, (list, tuple)) or len(position) != 2:
        raise ValueError("A location must be a pair of integers (x, y).")
    for value in position:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate '{value}' is not an integer.")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"Coordinate {value} is out of range (0-{MAP_SIZE})."
            )
    return int(position[0]), int(position[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        start_time: Simulated tick at which the order was created.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant_x / restaurant_y: Restaurant grid cell centre.
        customer_x / customer_y: Customer grid cell centre.
        distance: Distance travelled by the rider for this order.
        time_taken: Ticks between creation and completion.
        completion_time: Tick of completion (-1 while not completed).
        status: Lifecycle status string.
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: ``(customer_x, customer_y)`` in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rest_x, rest_y = validate_coordinate_pair(res_pos)
        cust_x, cust_y = validate_coordinate_pair(cus_pos)
        self.id: int = next(_ORDER_ID_SEQUENCE)
        self.start_time: int = int(globalvar.get_value("simulated_time") or 0)
        self.raw_restaurant: Tuple[int, int] = (rest_x, rest_y)
        self.raw_customer: Tuple[int, int] = (cust_x, cust_y)
        self.restaurant_x: int = cell_center(rest_x)
        self.restaurant_y: int = cell_center(rest_y)
        self.customer_x: int = cell_center(cust_x)
        self.customer_y: int = cell_center(cust_y)
        self.distance: float = 0.0
        self.time_taken: int = 0
        self.completion_time: int = -1
        self.status: str = STATUS_CREATED
        self.rider_id: Optional[int] = None
        logger.info("Order %d created: %s -> %s", self.id, self.raw_restaurant, self.raw_customer)

    @property
    def order_id(self) -> int:
        """Alias of :attr:`id`."""
        return self.id

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant grid cell centre as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer grid cell centre as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that was assigned to this order.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time: int, distance: float) -> None:
        """Mark the order as completed and record efficiency data.

        Args:
            completion_time: Simulated tick of delivery.
            distance: Distance travelled by the rider for this order.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.distance = float(distance)
        self.status = STATUS_COMPLETED
        logger.info(
            "Order %d completed at tick %d (time %d, distance %.1f)",
            self.id,
            self.completion_time,
            self.time_taken,
            self.distance,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "start_time": self.start_time,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "status": self.status,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
