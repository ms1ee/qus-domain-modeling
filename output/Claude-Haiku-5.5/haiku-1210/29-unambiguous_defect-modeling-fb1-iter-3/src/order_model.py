"""Order data model: coordinate validation, conversion and lifecycle."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

MAP_MIN = 0
MAP_MAX = 800

_PLANNER = PathPlanner()
_ID_COUNTER = itertools.count(1)


def validate_point(point: Sequence[Any]) -> Tuple[int, int]:
    """Validate a raw ``[x, y]`` input pair and clamp it to the map.

    Integer coordinates outside ``[0, 800]`` are clamped to the nearest map
    boundary (abnormal coordinates are corrected rather than rejected).

    Args:
        point: A list or tuple containing two integers.

    Returns:
        The validated pair as a tuple of ints within ``[0, 800]``.

    Raises:
        ValueError: If the input is not a pair or a value is not an integer.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("Coordinate must be a pair [x, y].")
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer.")
        if value < MAP_MIN or value > MAP_MAX:
            logger.warning(
                "Coordinate %d outside [%d, %d]; clamped.", value, MAP_MIN, MAP_MAX
            )
        result.append(min(max(value, MAP_MIN), MAP_MAX))
    return result[0], result[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant: Restaurant grid cell centre used for routing.
        customer: Customer grid cell centre used for routing.
        start_time: Simulated tick when the order was created.
        distance: Planned route length from restaurant to customer.
        time_taken: Ticks between creation and completion (0 until done).
        completion_time: Tick at which the order was delivered, or None.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, or None.
        accepted: True once the assigned rider has started the order.
        picked_up: True once the rider has reached the restaurant.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` of the restaurant; out-of-range values are
                clamped to ``[0, 800]``.
            cus_pos: ``[x, y]`` of the customer; out-of-range values are
                clamped to ``[0, 800]``.

        Raises:
            ValueError: If either coordinate pair is malformed.
        """
        self.raw_restaurant = validate_point(res_pos)
        self.raw_customer = validate_point(cus_pos)
        self.id = next(_ID_COUNTER)
        self.restaurant = _PLANNER.to_cell_center(self.raw_restaurant)
        self.customer = _PLANNER.to_cell_center(self.raw_customer)
        self.start_time = int(get_value("current_tick", 0) or 0)
        self.distance = _PLANNER.route_length(
            self.restaurant, _PLANNER.plan(self.restaurant, self.customer)
        )
        self.time_taken = 0
        self.completion_time: Optional[int] = None
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.accepted = False
        self.picked_up = False
        logger.info(
            "Order %d created: restaurant=%s customer=%s distance=%d",
            self.id,
            self.restaurant,
            self.customer,
            self.distance,
        )

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def accept(self) -> None:
        """Mark the order as accepted by its rider and start pickup."""
        self.accepted = True
        self.status = "picking_up"

    def mark_picked_up(self) -> None:
        """Mark that the rider has reached the restaurant."""
        self.picked_up = True
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at simulated time ``tick``.

        Records the completion time and the total time taken.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.status = "completed"
        logger.info(
            "Order %d completed at tick %d (took %d ticks)",
            self.id,
            tick,
            self.time_taken,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "start_time": self.start_time,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "restaurant_cell": list(self.restaurant),
            "customer_cell": list(self.customer),
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "status": self.status,
            "rider_id": self.rider_id,
        }
