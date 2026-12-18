"""Order data model and coordinate conversion.

Input coordinates in the range 0-800 are converted to the centre points of the
8x8 grid cells using ``center_x = (grid_x // 100) * 100 + 50``.
"""

import itertools
import logging

from globalvar import CELL_SIZE, GRID_SIZE, MAP_SIZE, get_value
from path_planner import manhattan

logger = logging.getLogger(__name__)

_order_ids = itertools.count(1)


def snap_to_grid_center(value):
    """Convert a 0-800 coordinate to the centre of its grid cell.

    Args:
        value (int): Raw coordinate on one axis.

    Returns:
        int: Cell centre coordinate, e.g. 130 -> 150, 800 -> 750.

    Raises:
        TypeError: If ``value`` is not an integer.
        ValueError: If ``value`` is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if value < 0 or value > MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
    cell = min(value // CELL_SIZE, GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple[int, int]): Restaurant grid centre point.
        cus_pos (tuple[int, int]): Customer grid centre point.
        status (str): One of "created", "assigned", "picking_up",
            "delivering", "completed".
        start_tick (int): Tick at which the order was created.
        rider_id (int | None): Assigned rider identifier.
        complete_tick (int | None): Tick at which delivery finished.
        time_taken (int | None): Ticks between creation and completion.
        distance (int): Manhattan distance restaurant -> customer.
        efficiency (float | None): Distance per tick on completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos (sequence[int]): Restaurant (x, y) in 0-800.
            cus_pos (sequence[int]): Customer (x, y) in 0-800.
        """
        self.id = next(_order_ids)
        self.res_pos = (snap_to_grid_center(res_pos[0]),
                        snap_to_grid_center(res_pos[1]))
        self.cus_pos = (snap_to_grid_center(cus_pos[0]),
                        snap_to_grid_center(cus_pos[1]))
        self.status = "created"
        self.start_tick = get_value("tick", 0)
        self.rider_id = None
        self.complete_tick = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.efficiency = None
        logger.debug("Created order %s: res=%s cus=%s",
                     self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id (int): Identifier of the target rider.

        Raises:
            ValueError: If no rider with ``rider_id`` exists.
        """
        riders = get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        logger.info("Order %s assigned to rider %s", self.id, rider_id)

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick (int): Tick at which the delivery was completed.
        """
        self.status = "completed"
        self.complete_tick = tick
        self.time_taken = tick - self.start_tick
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info("Order %s completed at tick %s", self.id, tick)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            dict: Order fields.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "start_tick": self.start_tick,
            "rider_id": self.rider_id,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
