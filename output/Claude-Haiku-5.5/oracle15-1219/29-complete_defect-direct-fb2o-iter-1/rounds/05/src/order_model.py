"""Order data model: coordinate conversion, lifecycle and settlement."""

import itertools
import logging

import globalvar

logger = logging.getLogger(__name__)

GRID_SIZE = 800
CELL_SIZE = 100
_ORDER_IDS = itertools.count(1)


def to_cell_center(value):
    """Convert a raw 0-800 coordinate to the center of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. The value 800 belongs to
    the last cell (index 7).

    Args:
        value: Integer coordinate in range 0-800.

    Returns:
        Integer cell center coordinate.

    Raises:
        TypeError: If value is not an integer.
        ValueError: If value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= GRID_SIZE:
        raise ValueError(f"coordinate {value} out of range 0-{GRID_SIZE}")
    cell = min(value // CELL_SIZE, GRID_SIZE // CELL_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        raw_res_pos / raw_cus_pos: Coordinates as entered by the user.
        res_pos / cus_pos: Grid cell center coordinates (x, y).
        status: "created", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        complete_time: Tick when the order was delivered, or None.
        time_taken: Ticks from creation to delivery, or None.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates in range 0-800.
            cus_pos: (x, y) customer coordinates in range 0-800.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = (
            to_cell_center(res_pos[0]),
            to_cell_center(res_pos[1]),
        )
        self.cus_pos = (
            to_cell_center(cus_pos[0]),
            to_cell_center(cus_pos[1]),
        )
        self.status = "created"
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.complete_time = None
        self.time_taken = None
        self.distance = _manhattan(self.res_pos, self.cus_pos)

    @property
    def efficiency(self):
        """Delivery efficiency as distance units per tick, or None."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to rider.orders.

        Args:
            rider_id: ID of the target rider.

        Raises:
            ValueError: If the order is already assigned or the rider does
                not exist.
        """
        if self.status != "created":
            raise ValueError(f"order #{self.id} is already {self.status}")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        logger.debug("Order #%d assigned to rider #%d", self.id, rider_id)

    def complete(self):
        """Mark the order delivered, record timing and settle funds.

        Income is the configured order fee; cost is distance // fuel_divisor.
        """
        if self.status == "completed":
            logger.warning("order #%d already completed", self.id)
            return
        now = globalvar.get_value("tick", 0)
        self.status = "completed"
        self.complete_time = now
        self.time_taken = max(0, now - self.start_time)
        config = globalvar.get_value("config", {}) or {}
        fee = int(config.get("order_fee", 150))
        divisor = max(1, int(config.get("fuel_divisor", 20)))
        cost = self.distance // divisor
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + fee - cost)
        logger.info(
            "Order #%d completed in %d ticks (fee %d, cost %d)",
            self.id,
            self.time_taken,
            fee,
            cost,
        )

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
