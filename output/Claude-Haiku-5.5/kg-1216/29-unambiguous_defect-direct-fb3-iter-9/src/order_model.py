"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are snapped to grid cell centers and
the routing access nodes are derived from them.
"""

import itertools
from typing import Optional, Sequence

import globalvar
from grid import access_node, manhattan, to_cell_center

_order_ids = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_input: Raw restaurant coordinates entered by the user.
        cus_input: Raw customer coordinates entered by the user.
        restaurant: Restaurant cell center ``(x, y)``.
        customer: Customer cell center ``(x, y)``.
        restaurant_node: Street intersection used to reach the restaurant.
        customer_node: Street intersection used to reach the customer.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed" or "rejected".
        rider_id: ID of the assigned rider, or None.
        start_time: Simulation tick when the order was created.
        assigned_time: Tick when the order was assigned, or None.
        completed_time: Tick when delivery finished, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``(x, y)`` of the restaurant, integers in 0-800.
            cus_pos: ``(x, y)`` of the customer, integers in 0-800.
        """
        self.id = next(_order_ids)
        self.res_input = (int(res_pos[0]), int(res_pos[1]))
        self.cus_input = (int(cus_pos[0]), int(cus_pos[1]))
        self.restaurant = to_cell_center(*self.res_input)
        self.customer = to_cell_center(*self.cus_input)
        self.restaurant_node = access_node(self.restaurant)
        self.customer_node = access_node(self.customer)
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.start_time = globalvar.get_value("tick", 0)
        self.assigned_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.reject_reason: Optional[str] = None

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.assigned_time = globalvar.get_value("tick", 0)
        self.status = "assigned"

    def mark_completed(self, time: Optional[int] = None) -> None:
        """Mark the order as delivered and record the completion time.

        Args:
            time: Completion tick; defaults to the current simulation tick.
        """
        self.completed_time = (time if time is not None
                               else globalvar.get_value("tick", 0))
        self.status = "completed"

    def reject(self, reason: str) -> None:
        """Mark the order as rejected (e.g. no rider capacity).

        Args:
            reason: Human-readable explanation.
        """
        self.status = "rejected"
        self.reject_reason = reason

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer cell centers."""
        return manhattan(self.restaurant, self.customer)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between creation and completion, or None if unfinished."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency: distance units per tick, or None."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
            "reject_reason": self.reject_reason,
        }
