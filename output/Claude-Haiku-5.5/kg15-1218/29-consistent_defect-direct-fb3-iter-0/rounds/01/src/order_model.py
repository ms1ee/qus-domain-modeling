"""Order data model and coordinate validation helpers."""

import itertools
import logging

import globalvar
from path_planner import INPUT_MAX, INPUT_MIN, manhattan, snap_to_grid

logger = logging.getLogger(__name__)

_ORDER_IDS = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


def validate_coordinate(value, label="coordinate"):
    """Validate a single coordinate value.

    Args:
        value: Integer or string containing an integer.
        label: Human readable name used in error messages.

    Returns:
        int: The validated integer value.

    Raises:
        ValueError: If the value is not an integer or is outside 0-1000.
    """
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    if isinstance(value, str):
        try:
            number = int(value.strip())
        except ValueError:
            raise ValueError(f"{label} '{value}' is not an integer") from None
    elif isinstance(value, int):
        number = value
    else:
        raise ValueError(f"{label} must be an integer")
    if not INPUT_MIN <= number <= INPUT_MAX:
        raise ValueError(
            f"{label} {number} is out of range {INPUT_MIN}-{INPUT_MAX}"
        )
    return number


def validate_coordinates(values):
    """Validate the four order coordinates.

    Args:
        values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        tuple[int, int, int, int]: The validated coordinates.

    Raises:
        ValueError: If the count is wrong or any value is invalid.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError(
            "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
        )
    return tuple(
        validate_coordinate(value, label)
        for value, label in zip(values, COORDINATE_LABELS)
    )


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incrementing).
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid position (top-left corner of its cell).
        cus_pos: Customer grid position (top-left corner of its cell).
        status: One of pending, assigned, picking_up, delivering,
            completed or rejected.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which the order was delivered.
        time_taken: Ticks between creation and delivery.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its locations to the grid.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates.
            cus_pos: ``(x, y)`` customer coordinates.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = snap_to_grid(*self.raw_res_pos)
        self.cus_pos = snap_to_grid(*self.raw_cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.pickup_time = None
        self.complete_time = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the chosen rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    @property
    def efficiency(self):
        """Delivery efficiency in grid units per tick.

        Returns:
            float | None: ``distance / time_taken``, or None when not completed
            or when no time was taken.
        """
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Serialise the order for JSON persistence.

        Returns:
            dict: Plain dictionary with the order's data.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return (
            f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
            f"status={self.status}, rider={self.rider_id})"
        )
