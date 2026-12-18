"""Order data model: coordinate validation, grid conversion and lifecycle."""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, grid_center

_order_ids = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _validate_coord(value: Any) -> int:
    """Ensure ``value`` is an int in the range 0-800 and return it.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside the map range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate {value!r} is not an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
    return value


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant: Grid-cell center of the restaurant.
        customer: Grid-cell center of the customer.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider id or None.
        start_time: Tick when the order was created.
        completion_time: Tick when delivery finished, or None.
        time_taken: Ticks from creation to completion, or None.
        distance: Street (Manhattan) distance between restaurant and customer centers.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Optional[Sequence[int]] = None) -> None:
        """Create an order.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``, or the full 4-element list
                ``[restaurant_x, restaurant_y, customer_x, customer_y]`` when
                ``cus_pos`` is None.
            cus_pos: ``(customer_x, customer_y)``.

        Raises:
            TypeError: For non-integer coordinates.
            ValueError: For wrong element counts or out-of-range coordinates.
        """
        if cus_pos is None:
            if len(res_pos) != 4:
                raise ValueError("order format is [restaurant_x, restaurant_y, customer_x, customer_y]")
            rx, ry, cx, cy = res_pos
        else:
            if len(res_pos) != 2 or len(cus_pos) != 2:
                raise ValueError("restaurant and customer positions must be (x, y) pairs")
            rx, ry = res_pos
            cx, cy = cus_pos
        rx, ry, cx, cy = (_validate_coord(v) for v in (rx, ry, cx, cy))

        self.id = next(_order_ids)
        self.raw_restaurant: Tuple[int, int] = (rx, ry)
        self.raw_customer: Tuple[int, int] = (cx, cy)
        self.restaurant: Tuple[int, int] = (grid_center(rx), grid_center(ry))
        self.customer: Tuple[int, int] = (grid_center(cx), grid_center(cy))
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = float(abs(self.restaurant[0] - self.customer[0])
                              + abs(self.restaurant[1] - self.customer[1]))

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: Completion tick; defaults to the current global tick.
        """
        if tick is None:
            tick = globalvar.get_value("current_tick", 0)
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.status = STATUS_COMPLETED

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance units per tick, or None if not completed."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "input": [*self.raw_restaurant, *self.raw_customer],
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
