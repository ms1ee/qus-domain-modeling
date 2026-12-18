"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are converted to grid cell centers
with ``center = (coord // 100) * 100 + 50`` during construction. The order
moves through the statuses pending, assigned, picking_up, delivering and
completed.
"""

import itertools

import globalvar
from grid_map import CELL_SIZE, GRID_DIMENSION, MAX_COORDINATE, \
    MIN_COORDINATE, manhattan

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)

_id_sequence = itertools.count(1)


def _current_tick():
    """Return the current simulated tick, defaulting to 0."""
    tick = globalvar.get_value("tick")
    return tick if tick is not None else 0


def to_cell_center(value):
    """Convert one raw coordinate to its grid cell center.

    Implements ``center = (value // 100) * 100 + 50`` after clamping the
    value to the map. Values at the far edge belong to the last cell.

    Args:
        value: Raw coordinate (int or float).

    Returns:
        Integer cell-center coordinate in ``[50, 750]``.
    """
    value = min(max(int(value), MIN_COORDINATE), MAX_COORDINATE)
    index = min(value // CELL_SIZE, GRID_DIMENSION - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to grid cell centers.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in range 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If either position does not have exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Positions must contain exactly two coordinates.")
        self.id = next(_id_sequence)
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = (to_cell_center(res_pos[0]),
                        to_cell_center(res_pos[1]))
        self.cus_pos = (to_cell_center(cus_pos[0]),
                        to_cell_center(cus_pos[1]))
        self.start_time = _current_tick()
        self.completion_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None

    def assign_to(self, rider_id):
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.completion_time = tick
        self.status = STATUS_COMPLETED

    def time_taken(self):
        """Return the number of ticks from creation to completion.

        Returns:
            Integer ticks, or ``None`` if the order is not completed.
        """
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency as distance units per tick.

        Returns:
            Float efficiency, or ``None`` if not completed or time is zero.
        """
        taken = self.time_taken()
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "order_id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
        }
