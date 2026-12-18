"""Order data model and coordinate conversion."""

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import system

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def cell_index(value: int) -> int:
    """Return the grid cell index (0-7) containing coordinate ``value``.

    Values at the far edge (800) are clamped to the last cell.
    """
    return min(max(int(value) // system.CELL_SIZE, 0), system.GRID_SIZE - 1)


def cell_center(value: int) -> int:
    """Convert a coordinate to the centre of its cell.

    Implements ``center = (value // 100) * 100 + 50``.
    """
    return cell_index(value) * system.CELL_SIZE + system.CELL_SIZE // 2


def grid_cell(point: Sequence[int]) -> Point:
    """Return the (column, row) grid cell of a map point."""
    return (cell_index(point[0]), cell_index(point[1]))


def cell_center_point(point: Sequence[int]) -> Point:
    """Return the cell-centre point for a map point."""
    return (cell_center(point[0]), cell_center(point[1]))


def validate_point(point: Any, label: str) -> Point:
    """Validate a ``[x, y]`` coordinate pair.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        The validated (x, y) tuple.

    Raises:
        ValueError: On wrong shape, non-integer values or out-of-range values.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} must be a pair [x, y].")
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers.")
        if not 0 <= value <= system.MAP_SIZE:
            raise ValueError(
                f"{label} coordinates must be between 0 and "
                f"{system.MAP_SIZE}, got {value}.")
        result.append(value)
    return (result[0], result[1])


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw map coordinates.

        Args:
            res_pos: Restaurant ``[x, y]`` (0-800).
            cus_pos: Customer ``[x, y]`` (0-800).

        Raises:
            ValueError: If either coordinate pair is invalid.
        """
        self.raw_res = validate_point(res_pos, "Restaurant")
        self.raw_cus = validate_point(cus_pos, "Customer")
        self.id = system.SystemManager.next_id("order")
        self.res_pos = cell_center_point(self.raw_res)
        self.cus_pos = cell_center_point(self.raw_cus)
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.created_tick = system.SystemManager.current_tick()
        self.finish_tick: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = 0
        self.efficiency = 0.0
        logger.info("Order #%d created: %s -> %s", self.id,
                    self.raw_res, self.raw_cus)

    @property
    def is_active(self) -> bool:
        """Return True while the order is not yet completed."""
        return self.status != "completed"

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the rider does not exist or the order is finished.
        """
        rider = system.SystemManager.find_rider(rider_id)
        if rider is None:
            raise ValueError(f"Rider #{rider_id} does not exist.")
        if not self.is_active:
            raise ValueError(f"Order #{self.id} is already completed.")
        self.rider_id = rider.rider_id
        self.status = "assigned"
        rider.orders.append(self)
        logger.info("Order #%d assigned to rider #%d", self.id, rider_id)

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        if tick is None:
            tick = system.SystemManager.current_tick()
        self.status = "completed"
        self.finish_tick = tick
        self.time_taken = max(1, tick - self.created_tick)
        self.efficiency = round(self.distance / self.time_taken, 2)
        logger.info("Order #%d completed in %d ticks", self.id, self.time_taken)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.raw_res),
            "customer": list(self.raw_cus),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "finish_tick": self.finish_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
