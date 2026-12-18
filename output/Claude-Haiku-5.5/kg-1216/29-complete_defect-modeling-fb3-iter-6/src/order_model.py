"""Order data model with coordinate normalisation and lifecycle tracking."""

from typing import Any, Dict, Sequence, Tuple

from globalvar import get_config, get_value, set_value
from path_planner import snap_to_cell_center

MAP_MIN = 0
MAP_MAX = 800


def _validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair of integers within the map range.

    Args:
        point: Sequence of two integers.
        label: Human readable name used in error messages.

    Returns:
        The validated pair as a tuple of ints.

    Raises:
        ValueError: If the shape, type, or range is invalid.
    """
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} position must be an (x, y) pair") from exc
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} {name} must be an integer")
        if not MAP_MIN <= value <= MAP_MAX:
            raise ValueError(
                f"{label} {name} {value} is out of range "
                f"{MAP_MIN}-{MAP_MAX}"
            )
    return x, y


def _next_order_id() -> int:
    """Return a new unique order identifier from the global counter."""
    next_id = int(get_value("order_id_counter", 0)) + 1
    set_value("order_id_counter", next_id)
    return next_id


def _now() -> int:
    """Return the current simulated tick."""
    return int(get_value("current_tick", 0))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        raw_restaurant: Restaurant coordinate as entered by the user.
        raw_customer: Customer coordinate as entered by the user.
        restaurant_pos: Grid cell center of the restaurant.
        customer_pos: Grid cell center of the customer.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer centers.
        time_taken: Ticks between creation and completion.
        efficiency: Distance covered per tick for completed orders.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` with values 0-800.
            cus_pos: ``(customer_x, customer_y)`` with values 0-800.

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        rx, ry = _validate_point(res_pos, "Restaurant")
        cx, cy = _validate_point(cus_pos, "Customer")
        grid_size = int(get_config("grid_size", 8))
        cell_size = int(get_config("cell_size", 100))

        self.id = _next_order_id()
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant_pos = snap_to_cell_center(rx, ry, grid_size, cell_size)
        self.customer_pos = snap_to_cell_center(cx, cy, grid_size, cell_size)
        self.status = self.PENDING
        self.rider_id = None
        self.start_time = _now()
        self.assigned_time = None
        self.pickup_time = None
        self.completion_time = None
        self.distance = float(
            abs(self.restaurant_pos[0] - self.customer_pos[0])
            + abs(self.restaurant_pos[1] - self.customer_pos[1])
        )
        self.time_taken = 0
        self.efficiency = 0.0

    def assign_to(self, rider_id: int) -> None:
        """Record the assignment of this order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.ASSIGNED
        self.assigned_time = _now()

    def start_pickup(self) -> None:
        """Mark that the assigned rider has started heading to the restaurant."""
        self.status = self.PICKING_UP

    def picked_up(self, tick: int) -> None:
        """Mark that the rider has collected the food and is delivering.

        Args:
            tick: Simulated tick of the pickup.
        """
        self.pickup_time = tick
        self.status = self.DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Simulated tick of delivery.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = self.distance
        self.status = self.COMPLETED

    def to_list(self) -> list:
        """Return the order as ``[restaurant_x, restaurant_y, cx, cy]``."""
        return [*self.raw_restaurant, *self.raw_customer]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "order": self.to_list(),
            "restaurant_pos": list(self.restaurant_pos),
            "customer_pos": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 4),
        }
