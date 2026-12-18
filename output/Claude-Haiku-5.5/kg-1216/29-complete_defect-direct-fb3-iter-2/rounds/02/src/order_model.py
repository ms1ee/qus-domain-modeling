"""Order data model and coordinate conversion helpers."""

import logging

from globalvar import get_value, set_value

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
DEFAULT_FEE_BASE = 50

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value):
    """Validate that a coordinate is an integer within the map range.

    Args:
        value: The coordinate to validate.

    Returns:
        The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def to_grid_center(value):
    """Convert a raw coordinate to the centre of its grid cell.

    Uses ``center = (grid // 100) * 100 + 50``. Values at or beyond the map
    edge (800) are clamped into the last cell, so the result is always 50-750.

    Args:
        value: Raw integer coordinate (0-800).

    Returns:
        Integer centre coordinate of the containing grid cell.
    """
    cell = min(max(int(value) // CELL_SIZE, 0), GRID_CELLS - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def _next_order_id():
    """Return the next unique order identifier."""
    order_id = get_value("order_id_counter", 0) + 1
    set_value("order_id_counter", order_id)
    return order_id


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid-centre position ``(x, y)``.
        cus_pos: Customer grid-centre position ``(x, y)``.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        assigned_time: Tick when the order was assigned, or None.
        complete_time: Tick when the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer in units.
        time_taken: Ticks between creation and completion, or None.
        efficiency: Distance covered per tick, or None until completed.
        fee: Income earned on completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Tuple ``(x, y)`` of the restaurant, range 0-800.
            cus_pos: Tuple ``(x, y)`` of the customer, range 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx = validate_coordinate(res_pos[0])
        ry = validate_coordinate(res_pos[1])
        cx = validate_coordinate(cus_pos[0])
        cy = validate_coordinate(cus_pos[1])

        self.id = _next_order_id()
        self.raw_res = (rx, ry)
        self.raw_cus = (cx, cy)
        self.res_pos = (to_grid_center(rx), to_grid_center(ry))
        self.cus_pos = (to_grid_center(cx), to_grid_center(cy))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = get_value("tick", 0)
        self.assigned_time = None
        self.complete_time = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken = None
        self.efficiency = None
        self.fee = 0
        logger.info("Order %d created: restaurant=%s customer=%s",
                    self.id, self.res_pos, self.cus_pos)

    def as_list(self):
        """Return the order in the ``[restaurant_x, restaurant_y, customer_x, customer_y]`` format.

        Returns:
            List of four integers using grid-centre coordinates.
        """
        return [self.res_pos[0], self.res_pos[1], self.cus_pos[0], self.cus_pos[1]]

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to the rider's order list.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed or the rider does not exist.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        riders = get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.assigned_time = get_value("tick", 0)
        self.status = STATUS_ASSIGNED
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, tick):
        """Mark the order as delivered, record efficiency data and pay the fee.

        Args:
            tick: The simulated tick at which delivery finished.

        Returns:
            The delivery fee credited to system funds.
        """
        self.status = STATUS_COMPLETED
        self.complete_time = tick
        self.time_taken = max(tick - self.start_time, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        config = get_value("config", {}) or {}
        base = config.get("delivery_fee_base", DEFAULT_FEE_BASE)
        self.fee = int(base) + self.distance // 10
        set_value("funds", get_value("funds", 0) + self.fee)
        logger.info("Order %d completed at tick %s (fee %d)", self.id, tick, self.fee)
        return self.fee

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary describing the order and its history.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "fee": self.fee,
        }
