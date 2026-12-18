"""Order data model.

An order stores its restaurant and customer locations snapped to the centre
of their grid cells, along with lifecycle information.
"""

import logging
import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from grid_map import snap_to_cell_center, validate_coordinate

logger = logging.getLogger(__name__)


def _next_order_id() -> int:
    """Increment and return the global order ID counter."""
    counter = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant cell-centre coordinates.
        customer_x, customer_y: Customer cell-centre coordinates.
        start_time: Simulation tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Euclidean distance between restaurant and customer.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``(x, y)`` of the restaurant, each in 0-800.
            cus_pos: ``(x, y)`` of the customer, each in 0-800.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        res_x, res_y = res_pos
        cus_x, cus_y = cus_pos
        validate_coordinate(res_x, "restaurant_x")
        validate_coordinate(res_y, "restaurant_y")
        validate_coordinate(cus_x, "customer_x")
        validate_coordinate(cus_y, "customer_y")

        self.id: int = _next_order_id()
        self.restaurant_x, self.restaurant_y = snap_to_cell_center(res_x, res_y)
        self.customer_x, self.customer_y = snap_to_cell_center(cus_x, cus_y)
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance: float = round(math.hypot(
            self.customer_x - self.restaurant_x,
            self.customer_y - self.restaurant_y), 2)
        self.status: str = "created"
        self.rider_id: Optional[int] = None

    @property
    def order_id(self) -> int:
        """Alias of ``id`` used in rider logs."""
        return self.id

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant centre point as a tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer centre point as a tuple."""
        return self.customer_x, self.customer_y

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
        }
