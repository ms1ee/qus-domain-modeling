"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``; the coordinates are converted to grid-cell centres.
"""

import globalvar
from config import (
    MAP_SIZE,
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_PENDING,
    euclidean,
    to_cell_center_point,
)


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


def _validate_point(point, label: str) -> tuple:
    """Validate an ``(x, y)`` input point.

    Args:
        point: Sequence of two integers.
        label: Human readable name used in error messages.

    Returns:
        tuple: Validated ``(x, y)`` integer tuple.

    Raises:
        ValueError: If the point is malformed or outside 0-800.
    """
    try:
        values = tuple(point)
    except TypeError as exc:
        raise ValueError(f"{label} position must be a pair of integers") from exc
    if len(values) != 2:
        raise ValueError(f"{label} position must contain exactly 2 values")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{label} coordinate {value} is outside 0-{MAP_SIZE}")
        result.append(value)
    return (result[0], result[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number (auto-incremented).
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell centre ``(x, y)``.
        cus_pos: Customer grid-cell centre ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Simulated time when the order was created.
        complete_tick: Simulated time when delivery finished, or None.
        distance: Euclidean distance between restaurant and customer centres.
    """

    _id_counter = 0

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order and convert its coordinates to cell centres.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in range 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If either point is invalid.
        """
        res = _validate_point(res_pos, "restaurant")
        cus = _validate_point(cus_pos, "customer")
        Order._id_counter += 1
        self.id = Order._id_counter
        self.raw_res_pos = res
        self.raw_cus_pos = cus
        self.res_pos = to_cell_center_point(res)
        self.cus_pos = to_cell_center_point(cus)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_tick = _current_tick()
        self.complete_tick = None
        self.distance = euclidean(self.res_pos, self.cus_pos)

    @classmethod
    def reset_counter(cls) -> None:
        """Reset the order id counter (used when the system is re-initialised)."""
        cls._id_counter = 0

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record the completion time.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = ORDER_COMPLETED
        self.complete_tick = tick

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def to_dict(self) -> dict:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            dict: Order data.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": round(self.distance, 2),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Order":
        """Rebuild an order from its dictionary form.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Order: Restored order object.
        """
        order = cls(tuple(data["res_pos"]), tuple(data["cus_pos"]))
        order.id = int(data["id"])
        Order._id_counter = max(Order._id_counter, order.id)
        order.status = data.get("status", ORDER_PENDING)
        order.rider_id = data.get("rider_id")
        order.start_tick = int(data.get("start_tick", 0))
        order.complete_tick = data.get("complete_tick")
        return order
