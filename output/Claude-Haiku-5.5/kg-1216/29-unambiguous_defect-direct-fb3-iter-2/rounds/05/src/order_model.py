"""Order data model and grid coordinate conversion helpers."""

import logging

import config
import globalvar

logger = logging.getLogger(__name__)


def clamp(value, low, high):
    """Clamp ``value`` into the inclusive range [low, high]."""
    return max(low, min(high, value))


def snap_to_grid(value):
    """Snap a coordinate to the nearest street intersection (multiple of 100).

    Args:
        value: Integer coordinate in 0..MAP_SIZE.

    Returns:
        Integer multiple of CELL_SIZE within 0..MAP_SIZE.
    """
    value = clamp(int(value), 0, config.MAP_SIZE)
    half = config.CELL_SIZE // 2
    snapped = ((value + half) // config.CELL_SIZE) * config.CELL_SIZE
    return min(snapped, config.MAP_SIZE)


def grid_cell_center(value):
    """Return the center of the grid cell containing ``value``.

    Formula: center = (value // 100) * 100 + 50, with boundary clamping so
    that values at or above MAP_SIZE use the last cell.

    Args:
        value: Integer coordinate in 0..MAP_SIZE.

    Returns:
        Integer cell-center coordinate.
    """
    value = clamp(int(value), 0, config.MAP_SIZE - 1)
    return (value // config.CELL_SIZE) * config.CELL_SIZE \
        + config.CELL_SIZE // 2


def validate_coordinate(value):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Value to check.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0..MAP_SIZE.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= config.MAP_SIZE:
        raise ValueError(
            f"coordinate {value} out of range 0-{config.MAP_SIZE}")
    return value


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time", 0)


def _orders_list():
    """Return the global list of orders, creating it if missing."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


def _next_order_id():
    """Return a new unique order id using the global counter."""
    next_id = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", next_id)
    return next_id


class Order:
    """A food delivery order from a restaurant to a customer.

    Coordinates given by the user are converted to grid cell centers
    (section 3.3/3.4 of the PRD).

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid cell center (x, y).
        cus_pos: Customer grid cell center (x, y).
        status: "pending", "assigned", "picking_up", "delivering"
            or "completed".
        rider_id: Assigned rider id, or None.
        created_at, assigned_at, started_at, completed_at: Tick stamps.
        distance: Manhattan distance restaurant -> customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick (set on completion).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant coordinates as (x, y) integers.
            cus_pos: Customer coordinates as (x, y) integers.
        """
        self.id = _next_order_id()
        self.res_pos = (grid_cell_center(res_pos[0]),
                        grid_cell_center(res_pos[1]))
        self.cus_pos = (grid_cell_center(cus_pos[0]),
                        grid_cell_center(cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.created_at = _now()
        self.assigned_at = None
        self.started_at = None
        self.completed_at = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None
        _orders_list().append(self)
        logger.info("Order %s created: restaurant=%s customer=%s",
                    self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to rider.orders.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the rider does not exist or the order is done.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        rider = next((r for r in globalvar.get_value("riders", [])
                      if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        if self in rider.orders:
            raise ValueError(f"order {self.id} already assigned")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_at = _now()
        logger.info("Order %s assigned to rider %s", self.id, rider_id)

    def mark_picking_up(self):
        """Mark that the rider has accepted the order and is heading out."""
        self.status = "picking_up"
        if self.started_at is None:
            self.started_at = _now()

    def mark_delivering(self):
        """Mark that the food has been collected and delivery has begun."""
        self.status = "delivering"

    def complete(self):
        """Complete the order, record efficiency and credit the delivery fee.

        The rider removes the order from its own list.
        """
        if self.status == "completed":
            return
        self.status = "completed"
        self.completed_at = _now()
        self.time_taken = self.completed_at - self.created_at
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)
        globalvar.get_value("order_history", []).append({
            "order_id": self.id,
            "rider_id": self.rider_id,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        })
        logger.info("Order %s completed in %s ticks",
                    self.id, self.time_taken)

    def to_dict(self):
        """Return a JSON-serialisable dictionary of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_at": self.created_at,
            "assigned_at": self.assigned_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from a dictionary produced by ``to_dict``.

        The order is not registered in the global list; the caller does that.

        Args:
            data: Dictionary with the order fields.

        Returns:
            A reconstructed Order instance.
        """
        obj = cls.__new__(cls)
        obj.id = int(data["id"])
        obj.res_pos = tuple(data["res_pos"])
        obj.cus_pos = tuple(data["cus_pos"])
        obj.status = data.get("status", "pending")
        obj.rider_id = data.get("rider_id")
        obj.created_at = data.get("created_at", 0)
        obj.assigned_at = data.get("assigned_at")
        obj.started_at = data.get("started_at")
        obj.completed_at = data.get("completed_at")
        obj.distance = data.get("distance", manhattan(obj.res_pos,
                                                      obj.cus_pos))
        obj.time_taken = data.get("time_taken")
        obj.efficiency = data.get("efficiency")
        return obj
