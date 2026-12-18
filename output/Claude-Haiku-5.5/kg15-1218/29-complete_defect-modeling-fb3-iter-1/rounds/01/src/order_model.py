"""Order data model."""

import globalvar
from path_planner import to_cell_center, validate_coordinate, manhattan


def _next_order_id() -> int:
    """Return the next unique order ID and advance the global counter."""
    counter = (globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order.

    Input format is ``res_pos=(restaurant_x, restaurant_y)`` and
    ``cus_pos=(customer_x, customer_y)`` with integer coordinates in 0-800.
    Coordinates are converted to the centers of their grid cells.

    Attributes:
        id: Unique order identifier.
        res_pos / cus_pos: Raw validated input coordinates.
        res_center / cus_center: Grid cell centers used for routing.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, or None.
        distance: Manhattan distance between cell centers.
        time_taken: Ticks from creation to delivery, or None.
        efficiency: Distance per tick for completed orders, or None.
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create and validate a new order.

        Args:
            res_pos: Sequence (restaurant_x, restaurant_y).
            cus_pos: Sequence (customer_x, customer_y).

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is outside 0-800.
        """
        rx = validate_coordinate(res_pos[0], "restaurant_x")
        ry = validate_coordinate(res_pos[1], "restaurant_y")
        cx = validate_coordinate(cus_pos[0], "customer_x")
        cy = validate_coordinate(cus_pos[1], "customer_y")

        self.id: int = _next_order_id()
        self.res_pos = (rx, ry)
        self.cus_pos = (cx, cy)
        self.res_center = (to_cell_center(rx), to_cell_center(ry))
        self.cus_center = (to_cell_center(cx), to_cell_center(cy))
        self.status: str = "pending"
        self.rider_id = None
        self.start_time: int = globalvar.get_value("current_tick") or 0
        self.completion_time = None
        self.distance: float = float(manhattan(self.res_center, self.cus_center))
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.status = "completed"
        self.completion_time = completion_time
        self.time_taken = max(completion_time - self.start_time, 0)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = self.distance

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "restaurant_center": list(self.res_center),
            "customer_center": list(self.cus_center),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
