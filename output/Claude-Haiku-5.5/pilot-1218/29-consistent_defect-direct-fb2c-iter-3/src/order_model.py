"""Order data model and coordinate helpers."""

import itertools

from globalvar import get_value

MAP_SIZE = 800          # map is 800x800 units
CELL_SIZE = 100         # each grid cell is 100x100 units
GRID_CELLS = 8          # 8x8 grid of cells
INPUT_MIN = 0           # accepted user input range
INPUT_MAX = 1000

_ORDER_IDS = itertools.count(1)


def to_grid_center(value):
    """Convert a coordinate to the center point of its grid cell.

    Uses center = (cell_index * 100) + 50, where cell_index = value // 100.
    The cell index is clamped to the 8x8 grid, so inputs at or beyond the
    map edge map to the last cell's center (750).

    Args:
        value: Integer-compatible coordinate.

    Returns:
        The integer coordinate of the cell center.

    Raises:
        ValueError: If ``value`` cannot be converted to an integer.
    """
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"coordinate must be an integer, got {value!r}") from exc
    cell_index = number // CELL_SIZE
    cell_index = max(0, min(cell_index, GRID_CELLS - 1))
    return cell_index * CELL_SIZE + CELL_SIZE // 2


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def current_tick():
    """Return the current simulated tick stored in the global store."""
    return get_value("tick", 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: (x, y) center of the restaurant's grid cell.
        cus_pos: (x, y) center of the customer's grid cell.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        created_tick: Tick when the order was created (start time).
        accepted_tick: Tick when the rider began the pickup.
        picked_up_tick: Tick when the rider reached the restaurant.
        completed_tick: Tick when the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        efficiency: Distance per tick of delivery time, set on completion.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates (0-1000, converted to
                the center of their grid cell).
            cus_pos: (x, y) customer coordinates (0-1000, converted to
                the center of their grid cell).
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = (to_grid_center(res_pos[0]), to_grid_center(res_pos[1]))
        self.cus_pos = (to_grid_center(cus_pos[0]), to_grid_center(cus_pos[1]))
        self.status = Order.PENDING
        self.rider_id = None
        self.created_tick = current_tick()
        self.accepted_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record that the order has been assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the assigned rider.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != Order.PENDING:
            raise ValueError(
                f"order {self.id} cannot be assigned from status {self.status}"
            )
        self.rider_id = rider_id
        self.status = Order.ASSIGNED

    def mark_completed(self, tick):
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Tick at which the delivery finished.
        """
        self.status = Order.COMPLETED
        self.completed_tick = tick
        taken = self.time_taken or 0
        self.efficiency = round(self.distance / max(taken, 1), 2)

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "accepted_tick": self.accepted_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
