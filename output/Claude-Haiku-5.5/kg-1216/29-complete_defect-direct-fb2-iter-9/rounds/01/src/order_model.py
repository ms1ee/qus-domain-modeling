"""Order data model: coordinate conversion, lifecycle and completion."""

import itertools
import logging

import globalvar
from path_planner import (
    access_coordinate,
    cell_center,
    manhattan,
    validate_coordinate,
)

logger = logging.getLogger(__name__)

DEFAULT_DELIVERY_FEE = 100

_order_ids = itertools.count(1)


def parse_point(pos, label: str):
    """Validate a ``(x, y)`` input pair.

    Args:
        pos: Sequence of two values.
        label: Name used in error messages (e.g. ``"restaurant"``).

    Returns:
        Tuple of two validated integers.

    Raises:
        ValueError: If the input is malformed or out of range.
    """
    try:
        values = list(pos)
    except TypeError:
        raise ValueError(f"{label} location must be a pair of integers") from None
    if len(values) != 2:
        raise ValueError(f"{label} location must contain exactly 2 values")
    try:
        return (validate_coordinate(values[0]), validate_coordinate(values[1]))
    except ValueError as exc:
        raise ValueError(f"{label} location: {exc}") from None


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        restaurant_input: Raw restaurant ``(x, y)`` as entered.
        customer_input: Raw customer ``(x, y)`` as entered.
        restaurant: Restaurant grid-cell center ``(x, y)``.
        customer: Customer grid-cell center ``(x, y)``.
        pickup_node: Street intersection used to reach the restaurant.
        dropoff_node: Street intersection used to reach the customer.
        distance: Manhattan distance between pickup and dropoff nodes.
        status: "pending", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: ID of the assigned rider or None.
        start_time: Tick when the order was created.
        picked_up_time: Tick when the rider reached the restaurant.
        complete_time: Tick when the order was delivered.
        time_taken: ``complete_time - start_time`` once completed.
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant location ``[x, y]`` in units (0-800).
            cus_pos: Customer location ``[x, y]`` in units (0-800).

        Raises:
            ValueError: If either location is invalid.
        """
        rx, ry = parse_point(res_pos, "restaurant")
        cx, cy = parse_point(cus_pos, "customer")
        self.id = next(_order_ids)
        self.restaurant_input = (rx, ry)
        self.customer_input = (cx, cy)
        self.restaurant = (cell_center(rx), cell_center(ry))
        self.customer = (cell_center(cx), cell_center(cy))
        self.pickup_node = (access_coordinate(rx), access_coordinate(ry))
        self.dropoff_node = (access_coordinate(cx), access_coordinate(cy))
        self.distance = manhattan(self.pickup_node, self.dropoff_node)
        self.status = "pending"
        self.rider_id = None
        self.start_time = int(globalvar.get_value("time", 0))
        self.picked_up_time = None
        self.complete_time = None
        self.time_taken = None

    @property
    def efficiency(self) -> float:
        """Return delivery efficiency in units per tick.

        Falls back to the raw distance when the order took no time.
        """
        if self.time_taken:
            return self.distance / self.time_taken
        return float(self.distance)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        if self.status == "pending":
            self.status = "assigned"

    def mark_picked_up(self, time: int) -> None:
        """Record the tick at which the food was collected.

        Args:
            time: Current simulated tick.
        """
        self.picked_up_time = int(time)

    def complete(self, time=None) -> None:
        """Mark the order as delivered, record metrics and credit the fee.

        Args:
            time: Completion tick; defaults to the current global tick.
        """
        if time is None:
            time = int(globalvar.get_value("time", 0))
        self.complete_time = int(time)
        self.time_taken = self.complete_time - self.start_time
        self.status = "completed"
        fee = int(globalvar.get_config("delivery_fee", DEFAULT_DELIVERY_FEE))
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)
        history = globalvar.get_value("order_history")
        if isinstance(history, list):
            history.append(self.to_dict())
        logger.info("Order %s completed at tick %s (taken %s)",
                    self.id, self.complete_time, self.time_taken)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the order.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant_input": list(self.restaurant_input),
            "customer_input": list(self.customer_input),
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "start_time": self.start_time,
            "picked_up_time": self.picked_up_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": round(self.efficiency, 4),
        }
