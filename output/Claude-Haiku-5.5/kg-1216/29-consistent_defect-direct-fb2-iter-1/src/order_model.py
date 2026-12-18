"""Order data model.

An order is created from a restaurant location and a customer location.
Input coordinates are snapped to the top-left corner of their 100x100 grid
cell (clamped to the 0-800 map range). An order moves through the statuses
pending -> assigned -> delivering -> completed.
"""

import logging

import globalvar
from path_planner import CELL_SIZE, GRID_MAX, PathPlanner

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def snap_to_cell(value) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values are clamped to [0, 800] first, so 150 becomes 100 and 1000
    becomes 800.

    Args:
        value: Raw coordinate (int-convertible).

    Returns:
        The snapped integer coordinate.

    Raises:
        ValueError: If the value cannot be converted to an integer.
    """
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"coordinate must be an integer, got {value!r}") from exc
    clamped = max(0, min(number, GRID_MAX))
    return min((clamped // CELL_SIZE) * CELL_SIZE, GRID_MAX)


def _find_rider(rider_id):
    """Return the rider with ``rider_id`` from the global rider list, or None."""
    for rider in globalvar.get_value("riders", []) or []:
        if rider.rider_id == rider_id:
            return rider
    return None


def _next_order_id() -> int:
    """Increment and return the global order id counter."""
    counter = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of pending, assigned, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        assigned_time: Simulated tick when the order was assigned.
        completed_time: Simulated tick when the order was delivered.
        distance: Manhattan route length from restaurant to customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: Sequence ``[x, y]`` of the restaurant location.
            cus_pos: Sequence ``[x, y]`` of the customer location.

        Raises:
            ValueError: If a position does not contain exactly two values
                or contains a non-integer.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must contain exactly two coordinates")
        self.id = _next_order_id()
        self.res_pos = (snap_to_cell(res_pos[0]), snap_to_cell(res_pos[1]))
        self.cus_pos = (snap_to_cell(cus_pos[0]), snap_to_cell(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("sim_time", 0))
        self.assigned_time = None
        self.completed_time = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id) -> None:
        """Assign this order to the rider with ``rider_id``.

        The order is appended to ``rider.orders``. The rider accepts it (state
        transition and ``accepted_order`` log entry) when its ``move()`` or
        ``sync_orders()`` is next run.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is not pending or the rider does not exist.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(f"order {self.id} is already {self.status}")
        rider = _find_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        self.rider_id = rider.rider_id
        self.assigned_time = int(globalvar.get_value("sim_time", 0))
        self.status = STATUS_ASSIGNED
        rider.orders.append(self)
        logger.info("Order %s assigned to rider %s", self.id, rider.rider_id)

    @property
    def time_taken(self):
        """Ticks from order creation to delivery, or None if not completed."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency as distance units per tick, or None."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def is_active(self) -> bool:
        """Return True if the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Order":
        """Rebuild an order from :meth:`to_dict` output without consuming an id."""
        order = cls.__new__(cls)
        order.id = int(data["id"])
        order.res_pos = tuple(data["res_pos"])
        order.cus_pos = tuple(data["cus_pos"])
        order.status = data.get("status", STATUS_PENDING)
        order.rider_id = data.get("rider_id")
        order.start_time = data.get("start_time", 0)
        order.assigned_time = data.get("assigned_time")
        order.completed_time = data.get("completed_time")
        order.distance = data.get("distance", PathPlanner.manhattan(order.res_pos, order.cus_pos))
        return order
