"""Order data model.

An order carries a restaurant (pickup) and a customer (dropoff) location given
as raw map coordinates in the range 0-800. They are converted to the centers of
the grid cells containing them, using ``center = (value // 100) * 100 + 50``.
"""

import itertools
import logging
from typing import Any, Dict, Sequence, Tuple

import config
import globalvar

logger = logging.getLogger(__name__)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

_order_ids = itertools.count(1)


def to_cell_center(value: int) -> int:
    """Map a raw coordinate to the center of its grid cell.

    Out-of-range values are clamped to the map boundary first, so 800 maps to
    the center of the last cell (750).

    Args:
        value: Raw coordinate.

    Returns:
        The cell center coordinate (50, 150, ..., 750).
    """
    clamped = min(max(int(value), 0), config.MAP_SIZE)
    index = min(clamped // config.CELL_SIZE, config.GRID_CELLS - 1)
    return index * config.CELL_SIZE + config.CELL_SIZE // 2


def _as_int(value: Any, label: str) -> int:
    """Convert ``value`` to an integer, rejecting non-integral input."""
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{label} must be an integer")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be an integer") from None


def _coerce_point(pos: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a ``[x, y]`` pair and return it as integers in range."""
    if len(pos) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates")
    x = _as_int(pos[0], f"{label} x")
    y = _as_int(pos[1], f"{label} y")
    for name, value in ((f"{label} x", x), (f"{label} y", y)):
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(f"{name} must be in range 0-{config.MAP_SIZE}, got {value}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Pickup cell center.
        customer_x, customer_y: Dropoff cell center.
        status: One of the ``STATUS_*`` constants.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, or None.
        distance: Distance travelled by the rider while serving the order.
        time_taken: Ticks between creation and completion, or None.
        settled: True once the delivery fee has been credited.
    """

    def __init__(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in range 0-800.
            cus_pos: ``[customer_x, customer_y]`` in range 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        rx, ry = _coerce_point(res_pos, "restaurant")
        cx, cy = _coerce_point(cus_pos, "customer")
        self.id = next(_order_ids)
        self.restaurant_x = to_cell_center(rx)
        self.restaurant_y = to_cell_center(ry)
        self.customer_x = to_cell_center(cx)
        self.customer_y = to_cell_center(cy)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.settled = False

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Pickup cell center as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Dropoff cell center as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that will serve this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order."""
        self.status = status

    def add_distance(self, amount: float) -> None:
        """Add travelled distance to the order."""
        self.distance += amount

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick``.

        Args:
            tick: Simulation tick of delivery.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(tick - self.start_time, 0)
        logger.info("Order %d completed at tick %d", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
