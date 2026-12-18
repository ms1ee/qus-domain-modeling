"""Order data model and coordinate transformation.

Input coordinates are converted to the top-left corner of the 100x100 grid
cell that contains them. Points at integer hundreds (100, 200, ...) therefore
stay unchanged.
"""

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def to_grid_origin(value: int) -> int:
    """Convert one coordinate to the origin of its grid cell.

    Values outside the map are clamped to 0..800 first. The result for 800
    is clamped to the last cell origin (700) because the map has 8 cells.

    Args:
        value: Raw coordinate.

    Returns:
        Top-left coordinate of the containing grid cell.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    cell = min(clamped // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE


def cell_center(value: int) -> int:
    """Return the center coordinate of the grid cell containing ``value``.

    Args:
        value: Raw coordinate.

    Returns:
        ``(grid_origin // 100) * 100 + 50``.
    """
    return to_grid_origin(value) + CELL_SIZE // 2


def _current_tick() -> int:
    """Return the current simulation tick from global state."""
    return int(globalvar.get_value("tick", 0) or 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incremented order identifier.
        res_pos: Restaurant grid origin ``(x, y)``.
        cus_pos: Customer grid origin ``(x, y)``.
        status: One of pending, assigned, delivering, completed, rejected.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned, or None.
        complete_tick: Tick at which delivery finished, or None.
    """

    _sequence = 0

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order and transform its coordinates to grid origins.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        Order._sequence += 1
        self.id = Order._sequence
        self.res_pos = (to_grid_origin(res_pos[0]), to_grid_origin(res_pos[1]))
        self.cus_pos = (to_grid_origin(cus_pos[0]), to_grid_origin(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = _current_tick()
        self.assigned_tick = None
        self.complete_tick = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        order list (see :meth:`rider.Rider.add_order`).

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _current_tick()

    def complete(self) -> None:
        """Mark the order as delivered and record the completion tick."""
        self.status = STATUS_COMPLETED
        self.complete_tick = _current_tick()

    def distance(self) -> int:
        """Return the Manhattan distance between restaurant and customer."""
        return abs(self.res_pos[0] - self.cus_pos[0]) + abs(self.res_pos[1] - self.cus_pos[1])

    def time_taken(self):
        """Return ticks from creation to completion, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def efficiency(self):
        """Return distance per tick for a completed order, or None."""
        taken = self.time_taken()
        if not taken:
            return None
        return round(self.distance() / taken, 2)

    def to_dict(self) -> dict:
        """Serialize the order into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance(),
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }
