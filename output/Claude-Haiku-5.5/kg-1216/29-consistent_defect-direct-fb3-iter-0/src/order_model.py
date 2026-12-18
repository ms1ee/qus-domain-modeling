"""Order data model: coordinate normalisation and order lifecycle."""

import itertools
import logging

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
GRID_CELL = 100
INPUT_MIN = 0
INPUT_MAX = 1000

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_order_counter = itertools.count(1)


def to_grid_point(x, y):
    """Convert raw coordinates to the top-left corner of their grid cell.

    Coordinates are clamped to the map range 0-800.

    Args:
        x (int): Raw X coordinate.
        y (int): Raw Y coordinate.

    Returns:
        tuple[int, int]: Grid point ``(gx, gy)`` with values in 0-800.
    """
    gx = int(x) // GRID_CELL * GRID_CELL
    gy = int(y) // GRID_CELL * GRID_CELL
    return min(max(gx, 0), MAP_SIZE), min(max(gy, 0), MAP_SIZE)


def manhattan_distance(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a (tuple[int, int]): First point.
        b (tuple[int, int]): Second point.

    Returns:
        int: ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def set_next_order_id(next_id):
    """Reset the order ID counter so the next issued ID is ``next_id``.

    Args:
        next_id (int): The next order ID to issue.
    """
    global _order_counter
    _order_counter = itertools.count(next_id)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        raw_res_pos (tuple[int, int]): Restaurant coordinates as entered.
        raw_cus_pos (tuple[int, int]): Customer coordinates as entered.
        res_pos (tuple[int, int]): Restaurant grid point.
        cus_pos (tuple[int, int]): Customer grid point.
        status (str): One of the ``ORDER_*`` status constants.
        rider_id (int | None): ID of the assigned rider.
        start_time (int): Tick when the order was created.
        completed_time (int | None): Tick when delivery finished.
        distance (int): Manhattan distance restaurant -> customer.
        time_taken (int | None): Ticks from creation to completion.
        efficiency (float | None): Distance units covered per tick (unrounded).
    """

    def __init__(self, res_pos, cus_pos):
        """Create a new order from raw restaurant and customer coordinates.

        Args:
            res_pos (sequence[int]): ``(x, y)`` of the restaurant, 0-1000.
            cus_pos (sequence[int]): ``(x, y)`` of the customer, 0-1000.
        """
        self.id = next(_order_counter)
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = to_grid_point(*self.raw_res_pos)
        self.cus_pos = to_grid_point(*self.raw_cus_pos)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("tick") or 0
        self.completed_time = None
        self.distance = manhattan_distance(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None
        logger.info("Order %d created: restaurant=%s customer=%s",
                    self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id (int): Identifier of the receiving rider.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, now):
        """Mark the order as delivered and record completion time and efficiency.

        Efficiency is the distance covered per tick
        (``distance / time_taken``); it is stored unrounded.

        Args:
            now (int): Tick at which delivery completed.
        """
        self.status = ORDER_COMPLETED
        self.completed_time = now
        self.time_taken = max(now - self.start_time, 0)
        self.efficiency = self.distance / max(self.time_taken, 1)
        logger.info("Order %d completed at tick %d", self.id, now)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            dict: Order fields.
        """
        return {
            "id": self.id,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from a dictionary produced by :meth:`to_dict`.

        Args:
            data (dict): Serialised order.

        Returns:
            Order: Restored order object.
        """
        order = cls(data["raw_res_pos"], data["raw_cus_pos"])
        order.id = data["id"]
        order.status = data["status"]
        order.rider_id = data["rider_id"]
        order.start_time = data["start_time"]
        order.completed_time = data["completed_time"]
        order.time_taken = data["time_taken"]
        order.efficiency = data["efficiency"]
        return order
