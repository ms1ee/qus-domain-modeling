"""Order data model with coordinate snapping and lifecycle tracking.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
Each input coordinate is snapped to the top-left corner of its 100x100 grid
cell. Lifecycle statuses are: created -> assigned -> picking_up -> delivering
-> completed.
"""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

logger = logging.getLogger(__name__)

GRID_CELL_SIZE = 100
MAP_MAX = 800

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_id_counter = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Snap a coordinate to the top-left corner of its grid cell.

    Args:
        value: Raw coordinate.

    Returns:
        ``(value // 100) * 100`` clamped to the map range [0, 800].
    """
    snapped = (int(value) // GRID_CELL_SIZE) * GRID_CELL_SIZE
    return max(0, min(snapped, MAP_MAX))


def snap_point(point: Sequence[int]) -> Point:
    """Snap an ``(x, y)`` pair to grid corners.

    Args:
        point: Raw coordinate pair.

    Returns:
        Snapped ``(x, y)`` tuple.
    """
    return (snap_to_grid(point[0]), snap_to_grid(point[1]))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Snapped restaurant corner ``(x, y)``.
        cus_pos: Snapped customer corner ``(x, y)``.
        status: Lifecycle status; ``"completed"`` after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which delivery finished.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its coordinates to grid corners.

        Args:
            res_pos: Restaurant ``(x, y)`` input coordinates.
            cus_pos: Customer ``(x, y)`` input coordinates.
        """
        self.id: int = next(_id_counter)
        self.res_pos: Point = snap_point(res_pos)
        self.cus_pos: Point = snap_point(cus_pos)
        self.status: str = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick", 0) or 0)
        self.pickup_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the chosen rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def start_pickup(self) -> None:
        """Mark the rider as en route to the restaurant."""
        self.status = STATUS_PICKING_UP

    def start_delivery(self, tick: int) -> None:
        """Record arrival at the restaurant and start delivery.

        Args:
            tick: Current simulation tick.
        """
        self.status = STATUS_DELIVERING
        self.pickup_time = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Current simulation tick.
        """
        self.status = STATUS_COMPLETED
        self.complete_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info("Order %s completed at tick %s", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
