"""Order model: input validation, grid conversion and order lifecycle."""

import logging
from typing import Any, Dict, Sequence

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
DEFAULT_DELIVERY_FEE = 120


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an integer.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def grid_index(value: int) -> int:
    """Return the grid index (0-7) of a coordinate along one axis.

    The far edge (800) is mapped into the last cell.

    Args:
        value: Validated coordinate.

    Returns:
        Grid index.
    """
    return min(value // CELL_SIZE, GRID_SIZE - 1)


def grid_center(value: int) -> int:
    """Return the centre of the grid cell containing ``value``.

    Args:
        value: Validated coordinate.

    Returns:
        Centre coordinate ``index * 100 + 50``.
    """
    return grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def _validate_point(point: Sequence[Any], label: str) -> tuple:
    """Validate an ``(x, y)`` pair.

    Args:
        point: Two-element sequence of coordinates.
        label: Name used in error messages.

    Returns:
        Tuple of two validated integers.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number (auto-incremented).
        res_pos: Validated restaurant input position ``(x, y)``.
        cus_pos: Validated customer input position ``(x, y)``.
        restaurant: Restaurant grid cell centre ``(x, y)``.
        customer: Customer grid cell centre ``(x, y)``.
        coordinates: Order data in the form ``[rx, ry, cx, cy]``.
        status: created, assigned, picking_up, delivering, completed,
            or cancelled.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was assigned.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        distance: Planned street distance restaurant to customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create and validate a new order.

        Args:
            res_pos: Restaurant position ``[x, y]`` (0-800).
            cus_pos: Customer position ``[x, y]`` (0-800).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = _validate_point(res_pos, "restaurant")
        cx, cy = _validate_point(cus_pos, "customer")
        counter = globalvar.get_value("order_id_counter", 0) + 1
        globalvar.set_value("order_id_counter", counter)

        self.id = counter
        self.res_pos = (rx, ry)
        self.cus_pos = (cx, cy)
        self.restaurant = (grid_center(rx), grid_center(ry))
        self.customer = (grid_center(cx), grid_center(cy))
        self.coordinates = [rx, ry, cx, cy]
        self.status = "created"
        self.rider_id = None
        self.created_at = globalvar.get_value("tick", 0)
        self.start_time = None
        self.pickup_time = None
        self.completion_time = None
        self.distance = 0
        logger.info("Order %s created: %s", self.id, self.coordinates)

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        self.start_time = globalvar.get_value("tick", 0)

    def mark_picked_up(self, tick: int) -> None:
        """Record the tick at which the rider reached the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.pickup_time = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and credit the delivery fee.

        Args:
            tick: Current simulated tick.
        """
        self.completion_time = tick
        self.status = "completed"
        config = globalvar.get_value("config") or {}
        fee = config.get("delivery_fee", DEFAULT_DELIVERY_FEE)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + fee)
        logger.info("Order %s completed at tick %s", self.id, tick)

    def cancel(self) -> None:
        """Mark the order as cancelled (no rider could be assigned)."""
        self.status = "cancelled"

    @property
    def duration(self):
        """Return the ticks from assignment to delivery, or None."""
        if self.start_time is None or self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self):
        """Return delivery efficiency as distance units per tick, or None."""
        duration = self.duration
        if not duration:
            return None
        return round(self.distance / duration, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order.

        Returns:
            Dictionary with the order's data.
        """
        return {
            "id": self.id,
            "coordinates": list(self.coordinates),
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
        }
