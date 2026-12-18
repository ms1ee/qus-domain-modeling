"""Order data model: coordinate validation, grid snapping and lifecycle."""

import logging

import config
import globalvar

logger = logging.getLogger(__name__)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_COMPLETED = "completed"


def snap_to_cell(value):
    """Convert a user coordinate to the top-left corner of its grid cell.

    Example: 150 -> 100, 199 -> 100, 800 -> 800.

    Args:
        value: Integer coordinate in the range 0-1000.

    Returns:
        Snapped integer coordinate (never larger than MAP_SIZE).

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not config.COORD_MIN <= value <= config.COORD_MAX:
        raise ValueError(
            f"coordinate {value} is outside {config.COORD_MIN}-{config.COORD_MAX}"
        )
    cells = min(value // config.CELL_SIZE, config.GRID_CELLS)
    return cells * config.CELL_SIZE


def _validate_point(point, label):
    """Validate and snap an ``[x, y]`` point."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be [x, y]") from None
    return (snap_to_cell(x), snap_to_cell(y))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique integer identifier (auto-incrementing).
        res_pos: Snapped restaurant position (x, y).
        cus_pos: Snapped customer position (x, y).
        status: "pending", "assigned" or "completed".
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        time_taken: Ticks from creation to completion, or None.
        distance: Manhattan distance between restaurant and customer.
    """

    _id_counter = 0

    def __init__(self, res_pos, cus_pos, order_id=None, start_time=None):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [x, y] restaurant location (0-1000, snapped to grid).
            cus_pos: [x, y] customer location (0-1000, snapped to grid).
            order_id: Optional explicit ID (used when loading saved state).
            start_time: Optional creation tick; defaults to the current tick.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.res_pos = _validate_point(res_pos, "restaurant")
        self.cus_pos = _validate_point(cus_pos, "customer")
        if order_id is None:
            Order._id_counter += 1
            order_id = Order._id_counter
        else:
            Order._id_counter = max(Order._id_counter, int(order_id))
        self.id = int(order_id)
        self.status = ORDER_PENDING
        self.rider_id = None
        if start_time is None:
            start_time = globalvar.get_value("current_tick", 0)
        self.start_time = int(start_time)
        self.completion_time = None
        self.time_taken = None
        self.distance = (
            abs(self.res_pos[0] - self.cus_pos[0])
            + abs(self.res_pos[1] - self.cus_pos[1])
        )
        logger.info("order %s created restaurant=%s customer=%s",
                    self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        logger.info("order %s assigned to rider %s", self.id, rider_id)

    def complete(self, completion_time):
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
        logger.info("order %s completed after %s ticks",
                    self.id, self.time_taken)

    @property
    def efficiency(self):
        """Delivery efficiency: distance units per tick, or None if unknown."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from the dictionary produced by ``to_dict``."""
        order = cls(data["res_pos"], data["cus_pos"],
                    order_id=data["id"], start_time=data["start_time"])
        order.status = data.get("status", ORDER_PENDING)
        order.rider_id = data.get("rider_id")
        order.completion_time = data.get("completion_time")
        order.time_taken = data.get("time_taken")
        return order
