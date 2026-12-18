"""Order data model: coordinate snapping, validation, and lifecycle state.

Order lifecycle: created -> assigned -> picking_up -> delivering -> completed.
"""

import itertools
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
import globalvar

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def snap_coordinate(value: int) -> int:
    """Snap a raw coordinate to the nearest street intersection.

    Restaurant and customer locations are placed on the nearest multiple of
    the cell size and clamped to the map boundaries.

    Args:
        value: Raw coordinate in units.

    Returns:
        The snapped coordinate.
    """
    cell = config.setting("cell_size")
    size = config.setting("map_size")
    snapped = int(value / cell + 0.5) * cell
    return max(0, min(size, snapped))


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate a four-element coordinate list.

    Args:
        values: Sequence of [restaurant_x, restaurant_y, customer_x, customer_y].

    Returns:
        The coordinates as a list of integers.

    Raises:
        ValueError: If the count, type, or range of any value is invalid.
    """
    if len(values) != 4:
        raise ValueError(
            "Exactly four coordinates are required: restaurant_x restaurant_y "
            "customer_x customer_y."
        )
    size = config.setting("map_size")
    result: List[int] = []
    for raw in values:
        if isinstance(raw, bool):
            raise ValueError(f"'{raw}' is not an integer.")
        if isinstance(raw, int):
            number = raw
        elif isinstance(raw, str):
            try:
                number = int(raw.strip())
            except ValueError:
                raise ValueError(f"'{raw}' is not an integer.") from None
        else:
            raise ValueError(f"'{raw}' is not an integer.")
        if not 0 <= number <= size:
            raise ValueError(f"Coordinate {number} is outside the range 0-{size}.")
        result.append(number)
    return result


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Snapped restaurant location (x, y).
        cus_pos: Snapped customer location (x, y).
        status: Lifecycle status string.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        completed_tick: Tick at which the order was delivered, or None.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its locations onto the street grid.

        Args:
            res_pos: Raw restaurant coordinates (x, y).
            cus_pos: Raw customer coordinates (x, y).
        """
        self.id: int = next(_ORDER_IDS)
        self.res_pos: Point = (snap_coordinate(int(res_pos[0])), snap_coordinate(int(res_pos[1])))
        self.cus_pos: Point = (snap_coordinate(int(cus_pos[0])), snap_coordinate(int(cus_pos[1])))
        self.status: str = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(globalvar.get_value("tick", 0))
        self.completed_tick: Optional[int] = None
        self.distance: int = abs(self.res_pos[0] - self.cus_pos[0]) + abs(
            self.res_pos[1] - self.cus_pos[1]
        )

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order has been assigned to.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        logger.info("Order %d assigned to rider %d.", self.id, rider_id)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record its completion time.

        Args:
            tick: Simulation tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        logger.info("Order %d completed at tick %d.", self.id, tick)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between order creation and delivery, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
        }
