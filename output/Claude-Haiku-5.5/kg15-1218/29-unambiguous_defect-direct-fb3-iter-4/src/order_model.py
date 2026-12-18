"""Order data model and coordinate conversion."""

import itertools

import config as cfg
import globalvar
from path_planner import manhattan

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

_ORDER_IDS = itertools.count(1)


def to_grid_center(value):
    """Convert a raw coordinate to the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``, clamping the cell index to
    the valid grid range so that the boundary value 800 maps to the last cell.

    Args:
        value (int): Raw coordinate in the range 0-800.

    Returns:
        int: Cell-centre coordinate.
    """
    cell = int(value) // cfg.CELL_SIZE
    cell = min(max(cell, 0), cfg.GRID_CELLS - 1)
    return cell * cfg.CELL_SIZE + cfg.CELL_SIZE // 2


def _as_point(value, label):
    """Validate a coordinate pair and return it as integers.

    Args:
        value (Sequence): Two-element coordinate sequence.
        label (str): Name used in error messages.

    Returns:
        tuple[int, int]: Validated integer coordinates.

    Raises:
        ValueError: If the value is malformed or out of range.
    """
    try:
        raw_x, raw_y = value
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a pair of coordinates") from exc
    coords = []
    for raw in (raw_x, raw_y):
        if isinstance(raw, bool):
            raise ValueError(f"{label} coordinates must be integers")
        try:
            number = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} coordinates must be integers") from exc
        if not cfg.MIN_COORD <= number <= cfg.MAX_COORD:
            raise ValueError(
                f"{label} coordinate {number} outside "
                f"{cfg.MIN_COORD}-{cfg.MAX_COORD}"
            )
        coords.append(number)
    return coords[0], coords[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_raw (tuple[int, int]): Raw restaurant coordinate as entered.
        cus_raw (tuple[int, int]): Raw customer coordinate as entered.
        res_pos (tuple[int, int]): Restaurant grid-centre position.
        cus_pos (tuple[int, int]): Customer grid-centre position.
        status (str): Lifecycle status (created, assigned, picking_up,
            delivering, completed, cancelled).
        rider_id (int | None): Assigned rider identifier.
        start_tick (int): Tick at which the order was created.
        assigned_tick (int | None): Tick at which the order was assigned.
        complete_tick (int | None): Tick at which delivery finished.
        distance (int): Manhattan distance between restaurant and customer.
        time_taken (int | None): Ticks from creation to completion.
        efficiency (float | None): Distance units covered per tick.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to grid centres.

        Args:
            res_pos (Sequence[int]): ``[restaurant_x, restaurant_y]``.
            cus_pos (Sequence[int]): ``[customer_x, customer_y]``.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.id = next(_ORDER_IDS)
        self.res_raw = _as_point(res_pos, "restaurant")
        self.cus_raw = _as_point(cus_pos, "customer")
        self.res_pos = (to_grid_center(self.res_raw[0]),
                        to_grid_center(self.res_raw[1]))
        self.cus_pos = (to_grid_center(self.cus_raw[0]),
                        to_grid_center(self.cus_raw[1]))
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.assigned_tick = None
        self.complete_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id (int): Identifier of the receiving rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = globalvar.get_value("tick", 0)

    def complete(self, tick):
        """Record completion time and delivery efficiency.

        Args:
            tick (int): Simulated tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.complete_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def cancel(self):
        """Mark the order as cancelled (used when dispatch fails)."""
        self.status = STATUS_CANCELLED

    def to_dict(self):
        """Serialise the order for JSON persistence.

        Returns:
            dict: Order fields as JSON-compatible values.
        """
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
